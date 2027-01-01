/**
 * What happens on a living map (core/living-map.js) when the DM presses Play.
 *
 * A map has cues: what is scripted in the scene, each with a name for the DM and
 * the acts it does. Some go by themselves one after another once Play is pressed
 * (`on: 'play'`), and some wait for the moment in the game (`on: 'press'`): "when
 * they open the chest", "the trap goes off".
 *
 *   cuesOf(map, page)     the cues that the scene's own text asks for
 *   begin(map)            how the map stands before anything happened
 *   doCue(state, cue)     how it stands after one. Pure: nothing is drawn or sent here
 *   asItStands(map, st)   the map with all of that laid over it, for the drawing and
 *                         for playersSee(), the only thing that leaves for the players
 *
 * The state is small and plain, so it is kept with what is on show (core/cast.js)
 * and a DM who loads the page again goes on where they were.
 */

import { bare, sentences } from './checks.js';
import { cap } from './store.js';
import { longHash, partsOf } from './pages.js';
import { inPieces } from './studio.js';
import { HABITS, LIGHTS, SKIES, calls, habitIn, isOf, isSpot, readLater, roomAt } from './living-map.js';
import { forms } from './adventure.js';
import { sceneOf } from './screen.js';

const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');
const cut = (s, n) => (str(s).length > n ? `${str(s).slice(0, n - 3).replace(/[\uD800-\uDBFF]$/, '').trimEnd()}...` : str(s));

/** What can be seen to happen: its name, and the sound of the app's own that goes with it. */
export const EFFECTS = { burst: ['A blast', 'crit'], fire: ['Flames', 'spell-cast'], shake: ['The ground shakes', 'hit'], glow: ['A glow', 'spell-cast'], smoke: ['Smoke', null], dart: ['Darts fly', 'hit'],
  water: ['Water rushes in', null], flash: ['Lightning', 'crit'], dust: ['Dust falls', null], roar: ['A roar', 'fumble'] };
/** What an act can do, for the DM who writes a cue. */
export const ACTS = { show: 'Show', hide: 'Hide', move: 'Move', fx: 'Something happens', say: 'Somebody says', light: 'The light', sky: 'The weather', look: 'Look at', does: 'Begins to' };
export const GROUPS = { party: 'The party', foes: 'All foes', people: 'All people', traps: 'The traps', all: 'The whole map' };

/* ------------------------------------------------------------------ */
/* the cues of a scene                                                 */
/* ------------------------------------------------------------------ */

const COMES = "reinforcements?|arrives?|appears?|emerges?|attacks?|ambush(?:es)?|bursts?|awakens?|wakes?|animates?|rises?|rise|leaps?|joins?|springs?|comes?|enters?|charges?|rush(?:es)?";
const GOES = 'flees?|retreats?|runs? away|withdraws?|surrenders?';
const ANY_FOE = "reinforcements?|enem(?:y|ies)|attackers?|foes?|monsters?";
const kinOf = (t) => t.id.replace(/#\d+$/, '');
/** Which foes do it: those a sentence has as the one who acts. "A smile appears on her face" is no foe's work. */
function whoDoes(t, map, verbs) {
  const does = (who) => new RegExp(`\\b(?:${who})\\b(?:\\s+(?!and\\b|but\\b|who\\b)[\\w'-]+){0,4}?\\s+(?:${verbs})\\b|\\b(?:attack|ambush)\\w*\\s+by\\s+(?:[\\w-]+\\s+){0,2}(?:${who})\\b`, 'i').test(t);
  const kinds = map ? [...new Map(map.things.filter((x) => x.kind === 'foe' && !x.late).map((x) => [kinOf(x), x]))] : [];
  const named = kinds.filter(([, x]) => x.kin && does([x.kin, ...x.kin.split(' ').filter((w) => w.length > 3)].map(forms).join('|')));
  return named.length ? named.map(([id]) => `all:${id}`) : does(ANY_FOE) || (verbs === COMES && /\breinforcements?\b/i.test(t)) ? ['foes'] : [];
}

/** What a sentence does on the map. Every rule looks for plain words, and a sentence it does not know only marks the moment. */
export function actsFor(text, { at = null, map = null } = {}) {
  const t = str(text);
  const acts = [];
  const fx = (kind) => acts.push({ do: 'fx', kind, at });
  if (/\b(?:explo\w+|blast\w*|erupt\w*|bursts?)\b/i.test(t) && !/\bbursts? (?:in|into|through|out)\b/i.test(t)) fx('burst');
  else if (/\b(?:fire|flames?|burn\w*|ignit\w*|lava)\b/i.test(t)) fx('fire');
  if (/\b(?:shak\w+|quake\w*|rumbl\w+|trembl\w+|collaps\w+|cave-?in)\b/i.test(t)) { fx('shake'); fx('dust'); }
  if (/\b(?:lightning|thunder\w*)\b/i.test(t)) fx('flash');
  if (/\b(?:darts?|arrows?|bolts?|spikes?|blades?|needles?)\b/i.test(t)) fx('dart');
  if (/\b(?:gas|smoke|fumes|poison cloud|spores?)\b/i.test(t)) fx('smoke');
  if (/\b(?:flood\w*|water (?:rushes|pours|rises)|waves? (?:crash|break)\w*)\b/i.test(t)) fx('water');
  if (/\b(?:glow\w*|magic(?:al)? (?:light|energy|circle)|runes?|portal|shimmer\w*|blinding light)\b/i.test(t)) fx('glow');
  if (/\b(?:roar\w*|howl\w*|scream\w*|bellow\w*|shriek\w*)\b/i.test(t)) fx('roar');
  if (/\b(?:(?:lights?|torch\w*|candles?|lanterns?) (?:go|goes|went) out|extinguish\w*|plunged? into darkness|falls? dark)\b/i.test(t)) acts.push({ do: 'light', to: 'dark' });
  if (/\b(?:starts? raining|rain begins|storm (?:breaks|begins|rolls))\b/i.test(t)) acts.push({ do: 'sky', to: 'storm' });
  const foes = !map || map.things.some((x) => x.kind === 'foe');
  for (const who of foes ? whoDoes(t, map, COMES).slice(0, 2) : []) acts.push({ do: 'move', who, to: 'party' }, { do: 'show', who });
  if (foes && !acts.some((a) => a.do === 'move')) for (const who of whoDoes(t, map, GOES).slice(0, 2)) acts.push({ do: 'move', who, to: 'away' });
  return acts.slice(0, 6);
}

const QUOTE = /[\u201c"]([^\u201c\u201d"]{6,220})[\u201d"]/g;
const SAYS = /\b(?:says?|said|calls?|cries|cry|shouts?|whispers?|asks?|mutters?|answers?|replies|growls?|yells?|tells?|greets?|warns?|begs?|hisses|snarls|murmurs|explains?|announces?|declares?|demands?|screams?|pleads?|adds?)\b/i;
const EARNED = /\bDC \d|\bchecks?\b|\bsaving throw\b|\bif\b|\bwhen\b|\bonce\b|\bunless\b/i;

/** What the DM's text has somebody say: [{ who, text, earned }]. `earned`: a check or an "if" stands before it. */
function quotesIn(paras, people) {
  const out = [];
  const in1 = (t) => people.map((p) => [p, calls(p.name).exec(t)?.index ?? -1]).filter(([, i]) => i >= 0);
  for (const para of paras) {
    for (const m of para.matchAll(QUOTE)) {
      const before = sentences(para.slice(0, m.index).replace(/[\u201c"][^\u201c\u201d"]*[\u201d"]/g, ' ... '));
      const after = para.slice(m.index + m[0].length).split(/[.!?\n]/)[0].slice(0, 60);
      const lead = /[.!?]$/.test(before.at(-1) || '.') && SAYS.test(after) ? '' : before.at(-1) || '';
      const verb = SAYS.exec(lead);
      let who = null;
      if (verb || SAYS.test(after) || /:\s*$/.test(lead)) {
        const near = lead ? in1(lead).filter(([, i]) => !verb || i < verb.index).sort((a, b) => b[1] - a[1]) : in1(after);
        who = near[0]?.[0] || null;
        if (!who && /\b(?:he|she|they|him|her|them)\b/i.test(lead || after)) { const last = in1(before.at(lead ? -2 : -1) || '').sort((a, b) => a[1] - b[1]); if (last.length === 1 || last[0]?.[1] === 0) who = last[0][0]; }
      }
      if (who) out.push({ who, text: m[1], earned: EARNED.test(`${before.slice(-2).join(' ')} ${after}`) });
    }
  }
  return out;
}

/**
 * The cues: [{ id, on, name, text, wait, acts }]. `text` is for the DM alone. `wait` is how
 * long this one has the stage before the next goes, in seconds.
 */
export function cuesOf(map, page = null, { lines = () => [] } = {}) {
  return map.kind === 'world' ? worldCues(map) : sceneCues(map, page, lines);
}

function sceneCues(map, page, lines) {
  const read = sceneOf(page);
  const cues = [];
  const cue = (key, on, name, acts, { text = '', wait = 4 } = {}) => { if (acts.length && !cues.some((c) => c.id === `cue:${key}`)) cues.push({ id: `cue:${key}`, on, name: cut(name, 90), text: cut(text, 400), wait, acts }); };
  const has = (kind) => map.things.some((t) => t.kind === kind);

  cue('in', 'play', has('hero') ? 'They come in' : 'The place', [{ do: 'look', at: 'all' }, ...(has('hero') ? [{ do: 'move', who: 'party', to: 'in' }] : [])], { wait: 3 });
  // What is read aloud, a piece at a time: it stands on the screen for as long as it takes to say.
  // The box of another room is read when they are in it.
  const later = readLater(page);
  const pieces = read.aloud.filter((p) => !later.has(p)).flatMap((p) => inPieces(bare(p.text), 420)).map((x) => (typeof x === 'string' ? x : x.text)).filter(Boolean);
  pieces.slice(0, 12).forEach((text, i) => cue(`read:${longHash(text)}`, 'play', `Read aloud${pieces.length > 1 ? ` ${i + 1} of ${pieces.length}` : ''}`, [{ do: 'say', who: null, text }], { text: 'The players see these words while you read them.', wait: Math.round(Math.max(5, text.length / 14)) }));

  const paras = partsOf(page).filter((p) => p.as !== 'read').flatMap((p) => p.text.split(/\n{2,}/)).map(bare);
  const persons = map.things.filter((t) => t.kind === 'person');
  const quotes = quotesIn(paras, persons);
  for (const p of persons) {
    const spoken = (lines(p) || [])[0];
    const own = quotes.filter((q) => q.who === p);
    // Recorded, it may still be what a check has to bring out of them.
    const earned = spoken ? own.some((q) => q.earned && (spoken.includes(q.text) || q.text.includes(spoken))) : own.length > 0;
    const words = spoken || own[0]?.text;
    // Somebody the players do not see yet comes on when the DM says so. What the DM's text has them say waits for the moment too.
    if (p.seen && earned) cue(`turn:${p.id}`, 'play', `${p.name} turns to them`, [{ do: 'look', at: p.id }, { do: 'move', who: p.id, to: 'step' }], { wait: 3 });
    cue(`speak:${p.id}`, p.seen && !earned ? 'play' : 'press', words ? `${p.name} speaks` : `${p.name} turns to them`, [{ do: 'look', at: p.id }, { do: 'show', who: p.id }, { do: 'move', who: p.id, to: 'step' }, ...(words ? [{ do: 'say', who: p.id, text: words }] : [])],
      { wait: words ? Math.max(4, Math.round(words.length / 13)) : 3 });
  }

  const box = ([p], name) => inPieces(bare(p.text), 420).map((x) => (typeof x === 'string' ? x : x.text)).filter(Boolean).forEach((text, i, all) => cue(`read:${longHash(text)}`, 'press', `Read aloud${name ? `: ${name}` : ''}${all.length > 1 ? ` ${i + 1} of ${all.length}` : ''}`, [{ do: 'say', who: null, text }], { text, wait: Math.round(Math.max(5, text.length / 14)) }));
  map.rooms.slice(1).forEach((r) => {
    cue(`room:${r.id}`, 'press', `They go into ${r.name || 'the next room'}`, [{ do: 'show', who: r.id }, { do: 'move', who: 'party', to: r.id }, { do: 'look', at: r.id }], { text: r.text, wait: 3 });
    [...later].filter(([, n]) => n === r.n).forEach((x) => box(x, r.name));
  });
  [...later].filter(([, n]) => !map.rooms.some((r) => r.n === n)).forEach((x) => box(x, ''));
  // Who is only spoken of comes out alone, and who comes later comes with the sentence that brings them.
  const apart = [...new Map(map.things.filter((t) => t.kind === 'foe' && t.apart).map((t) => [kinOf(t), t]))];
  const bring = (id) => [{ do: 'move', who: `all:${id}`, to: 'party' }, { do: 'show', who: `all:${id}` }];
  const brings = (text) => apart.filter(([, t]) => t.late && t.late === longHash(text)).flatMap(([id]) => bring(id)).slice(0, 4);
  for (const [id, t] of apart.filter(([, x]) => !x.late)) cue(`out:${id}`, 'press', `${t.kin} shows itself`, [{ do: 'look', at: 'all' }, ...bring(id)], { text: t.note, wait: 3 });
  if (map.things.some((t) => t.kind === 'foe' && !t.apart)) {
    // They go first and are shown then: the room that is shown with them is the one they come into.
    cue('foes', 'press', 'The foes show themselves', [{ do: 'look', at: 'all' }, { do: 'move', who: 'foes', to: 'party' }, { do: 'show', who: 'foes' }, { do: 'fx', kind: 'roar', at: 'foes' }], { text: 'Start the fight from Combat when it comes to blows.', wait: 3 });
  }
  read.waves.forEach((text) => cue(`wave:${longHash(text)}`, 'press', `Then: ${text}`, [...(brings(text).length ? [...brings(text), ...actsFor(text, { at: 'party' }).filter((a) => a.do !== 'move' && a.do !== 'show')] : actsFor(text, { at: 'foes', map })), { do: 'look', at: 'all' }], { text }));
  const traps = map.things.filter((t) => t.kind === 'trap');
  read.traps.forEach((t) => {
    const it = traps.find((x) => x.id === `trap:${longHash(t.text)}`);
    if (!it) return;
    const what = actsFor(`${t.harm || ''} ${t.text}`, { at: it.id, map: { things: [] } });
    cue(`trap:${it.id}`, 'press', 'The trap goes off', [{ do: 'show', who: it.id }, { do: 'look', at: it.id }, ...(what.length ? what : [{ do: 'fx', kind: 'burst', at: it.id }])], { text: t.text });
    cue(`found:${it.id}`, 'press', 'They find the trap', [{ do: 'show', who: it.id }, { do: 'look', at: it.id }], { text: t.text });
  });
  const sentenceOf = (f) => paras.flatMap(sentences).find((x) => x.includes(f.when) && x.includes(f.text)) || '';
  for (const f of read.ifs.filter((x) => !read.waves.some((w) => w.includes(x.when) && w.includes(x.text)))) cue(`if:${longHash(f.when + f.text)}`, 'press', `When ${f.when}`, [...brings(sentenceOf(f)), ...actsFor(f.text, { map }).filter((a) => !brings(sentenceOf(f)).length || !['move', 'show'].includes(a.do)), ...(/\b(?:finds?|discovers?|search\w*)\b/i.test(f.when) ? map.things.filter((t) => t.kind === 'item').slice(0, 1).map((t) => ({ do: 'show', who: t.id })) : []), { do: 'look', at: 'all' }], { text: cap(f.text) });
  for (const t of map.things.filter((x) => x.kind === 'item')) cue(`item:${t.id}`, 'press', `They find ${t.name}`, [{ do: 'show', who: t.id }, { do: 'look', at: t.id }, { do: 'fx', kind: 'glow', at: t.id }], { text: t.note });
  // One that goes over and over lies under all of it, from Play to Stop (modes/dm/map-desk.js).
  for (const s of map.things.filter((x) => x.kind === 'sound' && !x.loop)) cue(`sound:${s.id}`, 'press', `Sound: ${s.name}`, [{ do: 'sound', id: s.sound }], { wait: 1 });
  for (const t of map.things.filter((x) => x.kind === 'exit')) cue(`exit:${t.id}`, 'press', `They go on ${t.name.replace(/^To /, 'to ')}`, [{ do: 'show', who: t.id }, { do: 'move', who: 'party', to: t.id }], { wait: 3 });
  return cues;
}

function worldCues(map) {
  const here = map.lands.find((l) => l.here) || map.lands[0];
  if (!here) return [];
  const out = [{ id: 'cue:world', on: 'play', name: 'The whole world', text: '', wait: 5, acts: [{ do: 'look', at: 'all' }] },
    { id: 'cue:here', on: 'play', name: `Where the party is: ${here.name}`, text: '', wait: 4, acts: [{ do: 'show', who: here.id }, { do: 'look', at: here.id }] }];
  for (const l of map.lands) {
    if (l !== here) out.push({ id: `cue:go:${l.id}`, on: 'press', name: `They travel to ${l.name}`, text: l.note, wait: 6, acts: [{ do: 'show', who: l.id }, { do: 'look', at: 'all' }, { do: 'move', who: 'party', to: l.id }] });
  }
  for (const t of map.things.filter((x) => x.kind === 'place')) out.push({ id: `cue:place:${t.id}`, on: 'press', name: `They reach ${t.name}`, text: '', wait: 4, acts: [{ do: 'show', who: t.room }, { do: 'show', who: t.id }, { do: 'move', who: 'party', to: t.id }, { do: 'look', at: t.id }] });
  for (const [light, name] of [['night', 'Night falls'], ['day', 'Day breaks']]) out.push({ id: `cue:${light}`, on: 'press', name, text: '', wait: 3, acts: [{ do: 'light', to: light }] });
  return out;
}

/* ------------------------------------------------------------------ */
/* the cues the DM wrote or changed                                    */
/* ------------------------------------------------------------------ */

const known = (a) => a && typeof a === 'object' && (Object.hasOwn(ACTS, a.do) || a.do === 'sound');
/** What is kept of cues: { out: [ids left out], own: [cues], wait: {id: s}, on: {id: 'play'} }. */
export function withOwn(cues, kept) {
  const k = kept && typeof kept === 'object' ? kept : {};
  const out = new Set(list(k.out));
  const own = list(k.own).filter((c) => c && typeof c.id === 'string' && str(c.name).trim()).map((c) => ({ id: c.id, on: c.on === 'play' ? 'play' : 'press', name: cut(c.name, 90), text: cut(c.text, 400), wait: Number(c.wait) || 4, acts: list(c.acts).filter(known), own: true }));
  const on = k.on && typeof k.on === 'object' ? k.on : {};
  return [...cues.filter((c) => !out.has(c.id)), ...own].map((c) => (['play', 'press'].includes(on[c.id]) ? { ...c, on: on[c.id] } : c));
}

/* ------------------------------------------------------------------ */
/* how it stands                                                       */
/* ------------------------------------------------------------------ */

/** `salt` goes into the ids the players get. It is made anew for each showing, and only the DM has it. */
export const begin = (salt = '') => ({ salt, n: 0, seen: {}, at: {}, does: {}, light: null, sky: null, look: null, say: null, fx: [], done: [] });
/** Out of what was kept: whatever is odd in it is as at the beginning. */
export function readState(raw) {
  const s = raw && typeof raw === 'object' ? raw : {};
  const bag = (x) => (x && typeof x === 'object' && !Array.isArray(x) ? x : {});
  return { salt: str(s.salt), n: Number(s.n) || 0, seen: bag(s.seen), at: Object.fromEntries(Object.entries(bag(s.at)).filter(([, p]) => isSpot(p))), does: bag(s.does),
    light: Object.hasOwn(LIGHTS, s.light) ? s.light : null, sky: Object.hasOwn(SKIES, s.sky) ? s.sky : null, look: s.look && typeof s.look === 'object' ? s.look : null,
    say: s.say && typeof s.say === 'object' ? s.say : null, fx: list(s.fx).slice(-6), done: list(s.done) };
}

/** The map as it stands now. */
export function asItStands(map, state) {
  const see = (x) => (Object.hasOwn(state.seen, x.id) ? { ...x, seen: state.seen[x.id] === true } : x);
  return { ...map, light: state.light || map.light, sky: state.sky || map.sky, rooms: map.rooms.map(see), lands: map.lands.map(see),
    things: map.things.map((t) => {
      const at = state.at[t.id];
      const does = state.does[t.id];
      // Who has walked is in the room they stand in now, and is seen or not with that.
      return { ...see(t), ...(at ? { x: at[0], y: at[1], room: roomAt(map, at[0], at[1]) || t.room } : {}), ...(Object.hasOwn(HABITS, does) ? { does } : {}) };
    }) };
}

/** Which things a word names: one of them, a kind of them, or all in a room. */
function whoIs(map, who) {
  const kind = { party: ['hero', 'party'], foes: ['foe'], people: ['person'], traps: ['trap'] }[who];
  // Foes who come later or by themselves are none of the others until they are there.
  if (kind) return map.things.filter((t) => kind.includes(t.kind) && (!t.apart || t.seen));
  return map.things.filter((t) => isOf(t, who));
}
const middle = (all) => (all.length ? [all.reduce((n, t) => n + t.x, 0) / all.length, all.reduce((n, t) => n + t.y, 0) / all.length] : null);

/** Where "there" is: a spot, a thing, a room, a land, or a word of its own. */
function spotOf(map, to, from) {
  if (isSpot(to)) return to;
  const room = [...map.rooms, ...map.lands].find((r) => r.id === to);
  if (room) return [room.x - (map.kind === 'world' ? 0 : room.w * 0.18), room.y + (map.kind === 'world' ? room.h * 0.2 : 0)];
  if (to === 'party') return middle(whoIs(map, 'party'));
  if (to === 'in') { const r = map.rooms.find((x) => x.seen) || map.rooms[0]; return r && [from[0] + (r.x - from[0]) * 0.42, from[1] + (r.y - from[1]) * 0.42]; }
  if (to === 'away') return [map.w - 70, from[1]];
  const t = map.things.find((x) => x.id === to);
  return t ? [t.x - 64, t.y + 26] : null;
}

/** One act. `now` is the map as it stands at this moment. */
function doAct(map, state, a) {
  const now = asItStands(map, state);
  if (a.do === 'show' || a.do === 'hide') {
    const places = [...now.rooms, ...now.lands].filter((r) => r.id === a.who);
    const these = places.length ? [...places, ...(map.kind === 'scene' ? now.things.filter((t) => t.room === a.who && !t.secret && ['prop', 'person'].includes(t.kind)) : [])] : whoIs(now, a.who);
    // Shown where nobody sees the floor, it would stand in the dark: its room comes with it.
    const under = a.do === 'show' && !places.length ? these.map((t) => t.room).filter(Boolean) : [];
    return { ...state, seen: { ...state.seen, ...Object.fromEntries([...these.map((t) => t.id), ...under].map((id) => [id, a.do === 'show'])) } };
  }
  if (a.do === 'move') {
    const who = whoIs(now, a.who);
    const from = middle(who);
    if (!from) return state;
    if (a.to === 'step') {
      const party = middle(whoIs(now, 'party')) || [from[0] - 60, from[1]];
      const d = Math.hypot(party[0] - from[0], party[1] - from[1]) || 1;
      return { ...state, at: { ...state.at, ...Object.fromEntries(who.map((t) => [t.id, [Math.round(t.x + ((party[0] - from[0]) / d) * 46), Math.round(t.y + ((party[1] - from[1]) / d) * 46)]])) } };
    }
    const to = spotOf(now, a.to, from);
    if (!to) return state;
    // Foes come close and not on top of them. A group keeps the shape it walks in, drawn together.
    const gap = a.to === 'party' ? 190 : 0;
    const d = Math.hypot(to[0] - from[0], to[1] - from[1]) || 1;
    const go = Math.max(0, d - gap) / d;
    const close = who.length > 1 ? 0.75 : 1;
    const spot = (t) => [from[0] + (to[0] - from[0]) * go + (t.x - from[0]) * close, from[1] + (to[1] - from[1]) * go + (t.y - from[1]) * close]
      .map((v, i) => Math.round(Math.min((i ? map.h : map.w) - 40, Math.max(40, v))));
    return { ...state, at: { ...state.at, ...Object.fromEntries(who.map((t) => [t.id, spot(t)])) } };
  }
  if (a.do === 'fx' && Object.hasOwn(EFFECTS, a.kind)) {
    const at = (a.at && middle(whoIs(now, a.at))) || middle(now.rooms.filter((r) => r.seen)) || [map.w / 2, map.h / 2];
    return { ...state, n: state.n + 1, fx: [...state.fx, { n: state.n + 1, kind: a.kind, x: Math.round(at[0]), y: Math.round(at[1]), ...(typeof a.at === 'string' ? { of: a.at } : {}) }].slice(-6) };
  }
  if (a.do === 'say' && str(a.text).trim()) return { ...state, n: state.n + 1, say: { n: state.n + 1, who: a.who || null, text: str(a.text).trim() } };
  if (a.do === 'light' && Object.hasOwn(LIGHTS, a.to)) return { ...state, light: a.to };
  if (a.do === 'sky' && Object.hasOwn(SKIES, a.to)) return { ...state, sky: a.to };
  if (a.do === 'does' && Object.hasOwn(HABITS, a.to)) return { ...state, does: { ...state.does, ...Object.fromEntries(whoIs(now, a.who).map((t) => [t.id, a.to])) } };
  if (a.do === 'look') {
    if (a.at === 'all') return { ...state, look: null };
    const r = [...now.rooms, ...now.lands].find((x) => x.id === a.at);
    const at = r ? [r.x, r.y] : middle(whoIs(now, a.at));
    return at ? { ...state, look: { x: Math.round(at[0]), y: Math.round(at[1]), w: Math.round(r ? r.w * 1.7 : 620), of: a.at } } : state;
  }
  return state;
}

/** All that a cue does, at once: what was said before is over. */
export function doCue(map, state, cue) {
  const after = list(cue.acts).reduce((s, a) => doAct(map, s, a), { ...state, say: null });
  return { ...after, done: state.done.includes(cue.id) ? state.done : [...state.done, cue.id] };
}
/** What Play does next by itself, or null when all of that is done. */
export const nextCue = (cues, state) => cues.find((c) => c.on === 'play' && !state.done.includes(c.id)) || null;

/** One act in words, for the DM. */
export function actWords(map, a) {
  const kin = (id) => { const all = str(id).startsWith('all:') ? map.things.filter((t) => isOf(t, id)) : []; return all.length ? (all.length > 1 ? `${all[0].kin || all[0].name} (${all.length})` : all[0].name) : null; };
  const name = (id) => GROUPS[id] || kin(id) || [...map.things, ...map.rooms, ...map.lands].find((x) => x.id === id)?.name || 'this place';
  const low = (id) => (GROUPS[id] ? GROUPS[id].toLowerCase() : name(id));
  const many = ['foes', 'people'].includes(a.who) || map.things.filter((t) => str(a.who).startsWith('all:') && isOf(t, a.who)).length > 1;
  return a.do === 'show' ? `Shows ${low(a.who)}` : a.do === 'hide' ? `Hides ${low(a.who)}`
    : a.do === 'move' ? `${name(a.who)} ${isSpot(a.to) ? (many ? 'walk there' : 'walks there') : a.to === 'in' ? 'comes in' : a.to === 'step' ? 'steps closer' : a.to === 'away' ? (many ? 'run off' : 'runs off') : a.to === 'party' ? (many ? 'come at the party' : 'comes at the party') : `${many ? 'go' : 'goes'} to ${name(a.to).replace(/^To /, '')}`}`
      : a.do === 'fx' ? EFFECTS[a.kind]?.[0] || 'Something happens' : a.do === 'say' ? `${a.who ? name(a.who) : 'Read aloud'}: "${cut(a.text, 60)}"`
        : a.do === 'light' ? `Light: ${LIGHTS[a.to]}` : a.do === 'sky' ? `Weather: ${SKIES[a.to]}` : a.do === 'look' ? `Looks at ${low(a.at)}` : a.do === 'does' ? `${name(a.who)}: ${HABITS[a.to]?.toLowerCase()}` : a.do === 'sound' ? 'Plays the sound' : '';
}
