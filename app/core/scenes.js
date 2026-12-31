/**
 * A TALK (a social scene) as it is kept: records of the kind `scenes`.
 *
 * The rules of a talk are core/social.js and none of them is here. This file
 * says what a hero can play in one, saves each step ONCE, and writes down what
 * a talk leaves behind when it is over.
 *
 * ONE PRESS IS ONE STEP. A press has a mark, `act`, that whoever presses keeps
 * until they know what became of it. The mark is saved with the step, in
 * `acts`. So a press whose answer was lost, pressed again, finds its own mark
 * and does nothing. Every save of a talk goes through changeScene(), and each
 * one that changes anything raises `rev`: two steps made on the same talk at
 * the same moment always meet there, and the second is worked out again.
 *
 * WHAT IS IN A TALK IS THE DM'S. A phone is sent the few fields that
 * redact_scene() in tools/table.py puts together, and this file is on the
 * phone too: so it never imports the rules at its top. Who needs them hands
 * them in, or they are fetched when a talk is opened or ends.
 */

import { changeRecord, dataFile, db, soundAs } from './db.js';
import { getContext, log } from './events.js';
import { changeCampaign, standingEvent } from './campaign.js';
import { standAt } from './ripples.js';
import * as session from './session.js';

const ACTS_KEPT = 50;
const TALKS_KEPT = 20;
const WAITS = 'social_move';
export const PREPARE = 'prepare';

const list = (x) => (Array.isArray(x) ? x : []);
const isRecord = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
const said = (v) => typeof v === 'string' && v.trim() !== '';
const held = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
const clone = (x) => structuredClone(x);

/** So many random letters: nothing can be told from an id that is made like this. */
const letters = (n) => [...crypto.getRandomValues(new Uint8Array(n))]
  .map((b) => 'abcdefghijkmnpqrstuvwxyz23456789'[b % 32]).join('');

/* ------------------------------------------------------------------ */
/* what a talk has to look like                                        */
/* ------------------------------------------------------------------ */

// SCENE and SOCIAL of tools/shape.py, which refuses to save any other. One
// that was saved before that is read without the parts that are of the wrong
// kind. tests/test_scene_twice.py gives both the same broken talks.
const MOVES = [{ id: 'word', text: 'word', approach: 'word', found: 'plain' }];
const GATES = [{ id: 'word', axis: 'word', at: 'plain', text: 'word', open: 'plain' }];
const FEELS = { int: 'plain', trust: 'plain', respect: 'plain', fear: 'plain', affection: 'plain', suspicion: 'plain' };
const SOCIAL = { archetype: 'word', ...FEELS, motivations: MOVES, pitfalls: MOVES, gates: GATES, talks: [{ id: 'word', at: 'word' }] };
const STEP = {
  interest: 'plain', patience: 'plain', helped: 'plain', speaker: 'word',
  objections: [{ id: 'word', text: 'word', tags: ['word'], shown: 'plain', answered: 'plain' }],
  people: { '': { name: 'word', archetype: 'word', ...FEELS, start: 'plain', motivations: MOVES, pitfalls: MOVES, gates: GATES, reply: 'word' } },
  facts: [{ id: 'word', kind: 'word', text: 'word', turn: 'plain' }],
  claims: [{ id: 'word', npcId: 'word', text: 'word', turn: 'plain', caught: 'plain' }],
};
const SCENE = {
  id: 'word', campaignId: 'word', title: 'word', state: 'word', after: 'word', liveAt: 'word', sessionId: 'word',
  cast: ['word'], ...STEP, flat: 'plain', simple: 'plain', showInterest: 'plain', rev: 'plain',
  tokens: [{ id: 'word', heroId: 'word', kind: 'word', text: 'word', tags: ['word'], sessionId: 'word' }],
  heard: [{ id: 'word', heroId: 'word', what: 'word', throw: 'word' }],
  turns: [{ n: 'plain', heroId: 'word', token: { id: 'word', kind: 'word', text: 'word' }, moveId: 'word', replies: {}, hand: {} }],
  acts: ['word'],
  leans: { '': { up: ['word'], down: ['word'], off: ['word'], attitude: 'word' } },
  before: STEP, end: { how: 'word', deal: 'plain', id: 'word' },
  due: { people: [{ id: 'word', by: 'plain' }], faction: { id: 'word', by: 'plain' }, rumour: 'word', end: 'plain', secrets: [{}] },
};

const LISTS = ['cast', 'objections', 'facts', 'claims', 'tokens', 'heard', 'turns', 'acts'];
const STATES = ['ready', 'live', 'done'];
const number = (v, lo, hi, or) => (Number.isInteger(v) ? held(v, lo, hi) : or);
/** Somebody of whom nothing is known: a careful person who feels nothing yet. */
const nobody = (person) => ({ name: 'Somebody', archetype: 'keeper', int: 10, trust: 0, respect: 0, fear: 0, affection: 0, suspicion: 0,
  start: 0, reply: null, ...person, motivations: list(person?.motivations), pitfalls: list(person?.pitfalls), gates: list(person?.gates) });

/** A talk as every reader here can take it: no part of the wrong kind, and every list there. The one given is left as it is. */
export function soundScene(record) {
  if (!isRecord(record) || record._error) return record;
  const out = soundAs(clone(record), SCENE);
  for (const k of LISTS) out[k] = list(out[k]);
  out.objections = out.objections.map((o) => ({ ...o, tags: list(o.tags) }));
  out.title = out.title || '';
  out.state = STATES.includes(out.state) ? out.state : 'ready';
  out.interest = number(out.interest, 0, 5, 2);
  out.patience = number(out.patience, 0, 5, 3);
  out.rev = Number.isInteger(out.rev) ? out.rev : 0;
  out.people = isRecord(out.people) ? out.people : {};
  out.leans = isRecord(out.leans) ? out.leans : {};
  if (!out.cast.includes(out.speaker)) out.speaker = out.cast[0] || '';
  // One that is on has somebody to answer, whatever was lost.
  if (out.state !== 'ready') for (const id of new Set([...out.cast, out.speaker])) out.people[id] = nobody(out.people[id]);
  return out;
}

/** A person with `social` as the rules can read it, or without. The one given is left as it is. */
export const soundPerson = (npc) => {
  if (!isRecord(npc) || npc.social === undefined || npc.social === null) return npc;
  const { social, ...rest } = npc;
  return isRecord(social) ? { ...rest, social: soundAs(clone(social), SOCIAL) } : rest;
};

const homeId = (campaign) => (isRecord(campaign) ? campaign.id : campaign) || null;

/** The talks of one campaign (its record, its id, or null for those with none) that can be read. */
export const scenesOf = (rows, campaign) => list(rows).filter((s) => isRecord(s) && !s._error && (s.campaignId || null) === homeId(campaign))
  .map(soundScene);

/** The one that is on, or null. When two windows opened two, it is the one that opened first. */
export const liveOf = (rows, campaign) => scenesOf(rows, campaign).filter((s) => s.state === 'live')
  .sort((a, b) => String(a.liveAt || '').localeCompare(String(b.liveAt || '')))[0] || null;

/** A new talk, under an id of its own, so that saving it twice makes one: `db.add('scenes', ...)`. */
export const newScene = ({ campaignId = null, title = '', cast = [] } = {}) => ({
  id: `scn-${letters(10)}`, campaignId: campaignId || null, title, state: 'ready', cast: [...cast], speaker: cast[0] || '', after: '',
  interest: 2, patience: 3, flat: false, simple: false, showInterest: false, helped: false,
  objections: [], people: {}, facts: [], claims: [], tokens: [], heard: [], turns: [], before: null, rev: 0, acts: [], leans: {},
});

/* ------------------------------------------------------------------ */
/* one press, one step                                                 */
/* ------------------------------------------------------------------ */

const tried = new Set();      // presses that were sent, and whose fate this window may not know

const gone = () => Object.assign(new Error('That talk is not here any more.'), { status: 404, refused: true });

/**
 * Change a talk, once for each `act`. `fn` is given the talk as it is stored
 * and answers with the changed one; the same one back, or nothing, is no
 * change, and is not saved. It may run more than once. Gives the talk as it
 * is stored after it.
 *
 * It throws when it cannot say that the step is in. Then the same press, with
 * the same `act`, may be made again. `err.stored` is the talk as it is, when
 * that could be read.
 */
export async function changeScene(scene, fn, { act = letters(10) } = {}) {
  const change = (now) => {
    const here = soundScene(now);
    if (here.acts.includes(act)) return now;
    const next = fn(here);
    if (!next || next === here || JSON.stringify(next) === JSON.stringify(here)) return now;
    return { ...next, rev: here.rev + 1, acts: [...here.acts, act].slice(-ACTS_KEPT) };
  };
  // Pressed before: what is stored says whether that one is in, and the copy
  // in this window does not. A browser's own store takes any save as it comes,
  // so there it is always looked at first.
  const stored = { read: async () => { const now = await db.get('scenes', scene.id); if (!now) throw gone(); return now; } };
  const looks = tried.has(act) || db.mode !== 'server';
  tried.add(act);
  try {
    let out = soundScene(await changeRecord('scenes', scene, change, looks ? stored : {}));
    // Nothing to change in the copy that was here. That is an answer only when the stored one says it too.
    if (!looks && !out.acts.includes(act)) out = soundScene(await changeRecord('scenes', scene, change, stored));
    tried.delete(act);
    return out;
  } catch (err) {
    if (err.refused) throw err;
    // Somebody may have saved after us, and then the store cannot tell. The mark can.
    const now = await db.get('scenes', scene.id).catch(() => null);
    if (now) {
      if (list(now.acts).includes(act)) { tried.delete(act); return soundScene(now); }
      err.stored = soundScene(now);
    }
    throw err;
  }
}

/** What changeScene() did, and why it did not: { scene, refused }. `fn(now, no)` calls no('why') to refuse. */
async function step(scene, fn, act = letters(10)) {
  let refused = null;
  const out = await changeScene(scene, (now) => {
    refused = null;
    return fn(now, (why) => { refused = why; return now; });
  }, { act });
  // Its mark is in it: this press was saved, now or before.
  return { scene: out, refused: out.acts.includes(act) ? null : refused };
}

const engineOf = async (engine) => engine || import('./social.js');
/** The words of a talk, the players' half and the DM's in one. Null when either cannot be had. */
export async function talkWords() {
  try {
    return Object.assign({}, ...await Promise.all([dataFile('social.json'), dataFile('social-dm.json')]));
  } catch { return null; }
}
/** Why talkWords() gave nothing: at an open table the server gives them to the DM's seat alone. */
export const noWordsWhy = () => (session.isOpen() && !session.isDm()
  ? 'Only the DM of this table can open a talk. Join as the DM.' : 'The words for talks could not be read. Load the app again.');

async function rulesOf(rules) {
  const all = rules || await talkWords();
  if (!all) throw new Error(noWordsWhy());
  return all;
}

/**
 * Open a talk that is ready, with the people as they are now. One is on in a
 * campaign at a time, and none opens while the last one is not all written
 * down: they would start from feelings that are not in yet.
 *
 * @returns {{ scene, refused: null|'not_ready'|'nobody'|'other_live'|'due' }}
 */
export async function goLive(scene, { act = letters(10), rules = null, engine = null } = {}) {
  const [all, everybody, words, social] = await Promise.all([db.list('scenes'), db.list('npcs'), rulesOf(rules), engineOf(engine)]);
  const others = scenesOf(all, scene.campaignId).filter((s) => s.id !== scene.id);
  const persons = Object.fromEntries(everybody.filter((p) => !p._error).map((p) => [p.id, soundPerson(p)]));
  return step(scene, (now, no) => {
    if (now.state !== 'ready') return no('not_ready');
    if (others.some((s) => s.state === 'live')) return no('other_live');
    if (others.some((s) => s.state === 'done' && s.due)) return no('due');
    const { scene: open, refused } = social.openScene(now, persons, words);
    if (refused) return no(refused);
    return { ...open, liveAt: new Date().toISOString(), sessionId: getContext().sessionId || session.current()?.sessionId || null };
  }, act);
}

/* ------------------------------------------------------------------ */
/* what a hero can play                                                */
/* ------------------------------------------------------------------ */

const newestFirst = (events, type) => list(events).filter((e) => e?.type === type && isRecord(e.payload)).reverse();
const threadOf = (ev) => ev.payload.threadKey || ev.payload.what;

/**
 * What of the Story this hero can play in a talk: [{ id, kind, text, onlyMine }].
 * It is made out of what this reader was sent, so it holds nothing they may not
 * read. `events` oldest first, `given` the talk's own tokens for the hero,
 * `played` the ids that are played already.
 *
 * A promise that is still open is none: it is what the party owes, not what it
 * holds. Nor is anything a hero carries: a thing may be under a veil.
 */
export function handOf({ events = [], pages = [], heroId, given = [], played = [] }) {
  const mine = (type) => newestFirst(events, type).filter((e) => e.characterId === heroId);
  const used = new Set(newestFirst(events, 'secret_used').map(threadOf));
  const card = (id, kind, text, onlyMine = false) => ({ id, kind, text, onlyMine });
  const last = newestFirst(events, 'encounter_end')[0];
  const out = [
    ...list(given).filter((t) => !t.heroId || t.heroId === heroId).map((t) => card(t.id, t.kind, t.text)),
    ...mine('secret_learned').filter((e) => said(e.payload.what) && !used.has(threadOf(e)))
      .map((e) => card(e.id, 'secret', e.payload.what, e.for === 'me')),
    ...list(pages).filter((p) => p?.kind === 'handout' && said(p.name))
      .sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || ''))).map((p) => card(p.id, 'evidence', p.name)),
    ...mine('promise_kept').filter((e) => said(e.payload.to))
      .map((e) => card(e.id, 'favour', `Kept a promise to ${e.payload.to}${said(e.payload.what) ? `: ${e.payload.what}` : ''}`)),
    ...(last?.payload.outcome === 'won' ? [card(last.id, 'force', 'Won the last fight')] : []),
  ];
  return out.filter((t) => !played.includes(t.id));
}

/**
 * What a hero's own sheet brings to a roll of this skill: the number, the names of what helps and
 * hinders, the dice others gave, and the least its d20 counts as. A Help for the next check
 * (`next`) stays out and is not used up: a talk has a help of its own, once.
 */
export function ownRoll(derived, skill) {
  const own = derived?.skills?.[skill];
  const later = list(own?.next).map((x) => x.name);
  return { mod: own?.mod || 0, up: list(own?.tilt?.up).filter((n) => !later.includes(n)), down: [...list(own?.tilt?.down)],
    dice: list(own?.dice).map((d) => ({ ...d })), ...(own?.floor ? { floor: own.floor } : {}) };
}

/** Dice as they count for `own`: Reliable Talent lifts a low one. Lifting each lifts the one that is taken. */
export const lift = (dice, own) => dice.map((n) => Math.max(n, own?.floor?.at || 0));

/**
 * A move as the rules take it: what the phone or the panel said, with what the
 * DM ticked for this hero laid over it. How the person stands to the hero is
 * the DM's word alone, so one in the move itself counts for nothing.
 */
export function moveFor(scene, move) {
  const ticks = scene.leans?.[move.heroId] || {};
  const off = new Set(list(ticks.off));
  const side = (k) => [...new Set([...list(move.lean?.[k]).filter((name) => !off.has(name)), ...list(ticks[k])])];
  const [up, down] = [side('up'), side('down')];
  // Two that were typed on a phone and have no id would pass for one and the same.
  const token = move.token ? { ...move.token, id: move.token.id ?? move.id ?? null } : null;
  return { id: move.id ?? null, heroId: move.heroId ?? null, approach: move.approach, stance: move.stance, find: move.find ?? null, token,
    help: move.help === true, claim: said(move.claim) ? move.claim : null,
    lean: up.length || down.length ? { up, down } : null, attitude: ticks.attitude || null };
}

/** May these heroes, all of one seat, prepare something? Once in a session, and with none open once in the talk that is on. */
export const mayPrepare = (scenes, heroIds, sessionId = null) => !list(scenes)
  .filter((s) => (sessionId ? true : s.state === 'live')).flatMap((s) => list(s.tokens))
  .some((t) => t.kind === 'prep' && heroIds.includes(t.heroId) && (!sessionId || t.sessionId === sessionId));

/* ------------------------------------------------------------------ */
/* moves from the phones                                               */
/* ------------------------------------------------------------------ */

const sortOf = (line) => (line.payload.approach === PREPARE ? PREPARE : 'roll');
const alike = (a, b) => a.characterId === b.characterId && sortOf(a) === sortOf(b);

/** Every move of this talk that nobody has used or put aside, and whose dice were not played. Oldest first. */
function open(events, scene) {
  const heard = list(scene.heard);
  const seen = new Set(heard.map((h) => h.id));
  const played = new Set(heard.filter((h) => h.what === 'done' && h.throw).map((h) => `${h.heroId}|${h.throw}`));
  return list(events).filter((e) => e?.type === WAITS && e.payload?.sceneId === scene.id && !seen.has(e.id)
    && !(e.payload.throw && played.has(`${e.characterId}|${e.payload.throw}`)));
}

/** The moves that wait for the DM, as their lines: of each hero the newest roll and the newest thing prepared. Oldest first. */
export function waiting(events, scene) {
  const all = open(events, scene);
  return all.filter((e, i) => !all.slice(i + 1).some((later) => alike(e, later)));
}

const movesNow = () => db.queryEvents({ type: WAITS, limit: 0 });

async function storedOf(scene) {
  const now = await db.get('scenes', scene.id);
  if (!now) throw gone();
  return soundScene(now);
}

const asHeard = (line, what) => ({ id: line.id, heroId: line.characterId, what, throw: line.payload.throw ?? null });

/** This line heard, and every older one of the same sort by the same hero put aside: they changed their mind. */
function hear(now, line, moves, what) {
  const waits = open(moves, now);
  const at = waits.findIndex((e) => e.id === line.id);
  const older = (at < 0 ? [] : waits.slice(0, at)).filter((e) => alike(e, line));
  return { ...now, heard: [...now.heard, ...older.map((e) => asHeard(e, 'passed')), asHeard(line, what)] };
}

const isHeard = (now, line) => now.heard.some((h) => h.id === line.id)
  || (Boolean(line.payload.throw) && now.heard.some((h) => h.what === 'done' && h.heroId === line.characterId && h.throw === line.payload.throw));

/**
 * The DM uses a move. `fn` is given the talk and answers with the talk after
 * it, or with the very same one when the rules refuse it: then the move waits
 * on. It is looked at once more what waits, for the hero may have changed it
 * while the DM read.
 *
 * @returns {{ scene, refused: null|'used'|'newer'|'not_live', line? }} `line`: the newer one
 */
export async function useMove(scene, line, fn, { act = letters(10) } = {}) {
  const [now, moves] = await Promise.all([storedOf(scene), movesNow()]);
  if (now.acts.includes(act)) return { scene: now, refused: null };
  const newer = isHeard(now, line) ? null : waiting(moves, now).find((e) => alike(e, line) && e.id !== line.id);
  if (newer && now.state === 'live') return { scene: now, refused: 'newer', line: newer };
  return step(now, (here, no) => {
    if (isHeard(here, line)) return no('used');
    if (here.state !== 'live') return no('not_live');
    const next = fn(here);
    return !next || next === here ? here : hear(next, line, moves, 'done');
  }, act);
}

/** The DM puts a move aside. @returns {{ scene, refused: null|'used' }} */
export async function passMove(scene, line, { act = letters(10) } = {}) {
  const [now, moves] = await Promise.all([storedOf(scene), movesNow()]);
  return step(now, (here, no) => (isHeard(here, line) ? no('used') : hear(here, line, moves, 'passed')), act);
}

const SAYS = ['approach', 'stance', 'find', 'skill', 'bonus', 'dice', 'total', 'claim', 'say', 'lean', 'added', 'from', 'throw'];

/**
 * A phone sends the DM a move. `move.id` is the line's own: sent once more with
 * the same id and the same words it is the same line, and is there once.
 */
export function sendMove(scene, move, hero) {
  const { token } = move;
  const payload = { sceneId: scene.id, ...Object.fromEntries(SAYS.map((k) => [k, move[k] ?? null])), help: move.help === true,
    token: token ? { id: token.id ?? null, kind: token.kind, text: token.text } : null };
  return log(WAITS, payload, { id: move.id || `ev-${letters(20)}`, characterId: homeId(hero), campaignId: scene.campaignId });
}

/* ------------------------------------------------------------------ */
/* the end                                                             */
/* ------------------------------------------------------------------ */

/**
 * The secrets that were played: { n, heroId, what, threadKey, for }. One that
 * only its hero reads is in no line the DM has. Its words came with the move,
 * and the DM knows it now. `learned`: the `secret_learned` lines of everybody.
 */
function secretsIn(scene, learned) {
  const played = scene.turns.filter((t) => t.heroId && t.token?.kind === 'secret' && t.token.id);
  const own = new Set(scene.tokens.map((t) => t.id));
  return played.flatMap((t) => {
    const same = learned.filter((e) => e.id === t.token.id);
    const line = same.find((e) => e.characterId === t.heroId);
    // Another hero's secret is not theirs to use up: no hand holds it, so it came by no honest way.
    if (!line && same.length) return [];
    // One the DM made up on the spot is in nobody's Story.
    if (!line && (!t.moveId || own.has(t.token.id))) return [];
    const what = said(line?.payload?.what) ? line.payload.what : t.token.text;
    return [{ n: t.n, heroId: t.heroId, what, threadKey: line?.payload?.threadKey || what,
      for: line && line.for !== 'dm' && line.for !== 'me' ? 'party' : 'dm' }];
  });
}

/** Save a change of a record that shows by itself whether it is in. Gives the record, or null when there is none. */
async function surely(kind, id, isIn, save) {
  const now = await db.get(kind, id);
  if (!now || now._error || isIn(now)) return now || null;
  try { return await save(now); } catch (err) {
    if (err.status === 404) return null;
    const there = await db.get(kind, id).catch(() => null);
    if (there && isIn(there)) return there;
    throw err;
  }
}

/** One line in the Story, by an id that says which: looked for first, so it is there once. */
async function once(type, payload, { id, characterId = null, ...opts }) {
  const there = await db.queryEvents({ type, limit: 0 });
  if (there.some((e) => e.id === id && (e.characterId || null) === characterId)) return;
  await log(type, payload, { ...opts, id, characterId });
}

const isDone = (due) => !list(due.people).length && !due.faction && !said(due.rumour) && !list(due.secrets).length && !due.end;

/** The talk with this taken out of what is still to be written. Whoever left it in the meantime is not overruled. */
const tick = (scene, take) => changeScene(scene, (now) => {
  if (!now.due) return now;
  const { due, ...rest } = now;
  const left = take(due);
  return isDone(left) ? rest : { ...rest, due: left };
});

const writing = new Map();    // one for each talk that is being written down right now

/** Write down all that is due. Two presses at once take turns, and the second finds nothing left. */
function writeDown(from, social) {
  const turn = (writing.get(from.id) || Promise.resolve()).catch(() => {}).then(async () => {
    const now = await storedOf(from).catch((err) => { if (!err.refused) err.stored = from; throw err; });
    return now.due ? writeAll(now, social) : { scene: now, refused: null, gone: [] };
  });
  writing.set(from.id, turn);
  return turn.finally(() => { if (writing.get(from.id) === turn) writing.delete(from.id); });
}

/** One thing after the other, each looked for first. Gives the talk without it. */
async function writeAll(from, social) {
  let scene = from;
  const at = { campaignId: scene.campaignId };
  const names = [];
  try {
    for (const { id, by } of list(scene.due?.people)) {
      if (!scene.due) break;
      const isIn = (npc) => list(npc.social?.talks).some((t) => t?.id === scene.id);
      const talk = scene;
      const npc = await surely('npcs', id, isIn, (now) => changeRecord('npcs', now, (n) => social.settlePerson(soundPerson(n), talk, by)));
      if (!npc) names.push(scene.people[id]?.name || 'Somebody');
      // The others read what a person thinks of the party, so not of one they have not met.
      else if (by && !npc._error && npc.shown !== false) {
        await once('npc_relationship', { name: npc.name, delta: by, disposition: Number(npc.disposition) || 0, threadKey: npc.name },
          { id: `${scene.id}:r${scene.cast.indexOf(id)}`, ...at });
      }
      if (npc?._error) throw new Error(`${scene.people[id]?.name || 'Somebody'} cannot be read, so how they took it is not written down.`);
      scene = await tick(scene, (due) => ({ ...due, people: list(due.people).filter((p) => p.id !== id) }));
    }
    if (scene.due?.faction) {
      const { faction } = scene.due;
      const isIn = (c) => list(c.talks?.[faction.id]).includes(scene.id);
      const talk = scene;
      const camp = scene.campaignId ? await surely('campaigns', scene.campaignId, isIn, (now) => changeCampaign(now, (c) => {
        const f = list(c.factions).find((x) => x?.id === faction.id);
        const written = list(c.talks?.[faction.id]);
        if (!f || written.includes(talk.id)) return c;
        standAt(f.id, (Number(f.standing) || 0) + faction.by)(c);
        // On the campaign and not on the faction, which every phone is sent.
        c.talks = { ...(isRecord(c.talks) ? c.talks : {}), [f.id]: [...written, talk.id].slice(-TALKS_KEPT) };
        return c;
      })) : null;
      if (camp?._error) throw new Error('The campaign cannot be read, so the standing is not written down.');
      const f = list(camp?.factions).find((x) => x?.id === faction.id);
      if (f) {
        const ev = standingEvent(camp, f, f.standing);
        await once(ev.type, ev.payload, { id: `${scene.id}:faction`, ...at });
      }
      scene = await tick(scene, (due) => ({ ...due, faction: null }));
    }
    for (const s of list(scene.due?.secrets)) {
      if (!scene.due) break;
      await once('secret_used', { what: s.what, how: 'Used in a talk', threadKey: s.threadKey },
        { id: `${scene.id}:s${s.n}`, characterId: s.heroId, for: s.for, ...at });
      scene = await tick(scene, (due) => ({ ...due, secrets: list(due.secrets).filter((x) => x.n !== s.n) }));
    }
    if (said(scene.due?.rumour)) {
      await once('rumour_heard', { what: scene.due.rumour, threadKey: `rumour:${scene.id}` }, { id: `${scene.id}:rumour`, ...at });
      scene = await tick(scene, (due) => ({ ...due, rumour: null }));
    }
    if (scene.due?.end) {
      await once('social_end', { sceneId: scene.id, title: scene.title, npcIds: scene.cast, deal: scene.end?.deal ?? null,
        how: scene.end?.how ?? null, turns: scene.turns.length }, { id: `${scene.id}:end`, ...at });
      scene = await tick(scene, (due) => ({ ...due, end: false }));
    }
  } catch (err) {
    err.stored = isRecord(err.stored) && err.stored.id === scene.id ? soundScene(err.stored) : scene;
    throw err;
  }
  return { scene, refused: null, gone: names };
}

/**
 * End a talk, and write down what it leaves behind: how each person thinks and
 * feels, the standing of one faction, the secrets that were played, a rumour,
 * and that it is over.
 *
 * The end is one save, and holds all that is still to be written (`due`) with
 * the DM's ticks in it. So whoever goes on, this window or another one after a
 * reload, needs nothing but the talk: call it without `how`. Each thing is
 * looked for before it is written, and leaves `due` when it is in.
 *
 * @param {object} scene
 * @param {{ how, deal, faction, rumour, tell, people }} choices
 *   `faction` an id or null; `rumour` the line, and `tell` false for none;
 *   `people` id -> false for one whose regard is to stay as it was
 * @returns {{ scene, refused: null|'not_live', gone: string[] }} `gone`: who was removed since
 */
export async function finish(scene, choices = {}, { act = letters(10), rules = null, engine = null } = {}) {
  const social = await engineOf(engine);
  const { how = null, deal = null, faction = null, rumour, tell = true, people = {} } = choices;
  if (!how) {
    const now = await storedOf(scene);
    return now.state === 'done' && now.due ? writeDown(now, social) : { scene: now, refused: null, gone: [] };
  }
  const [words, everybody, learned] = await Promise.all([rulesOf(rules), db.list('npcs'), db.queryEvents({ type: 'secret_learned', limit: 0 })]);
  const regard = new Map(everybody.filter((p) => !p._error).map((p) => [p.id, Number(p.disposition) || 0]));
  const { scene: over, refused } = await step(scene, (now, no) => {
    if (now.state !== 'live') return no('not_live');
    const out = social.endOf(now, { how, deal, faction }, words);
    if (out.refused) return no(out.refused);
    // It is written down here whether their regard moves. Later, it may stand at its end because of this very talk.
    const moves = (id) => people?.[id] !== false && !(out.by[id] > 0 ? regard.get(id) >= 5 : regard.get(id) <= -5);
    const line = rumour === undefined ? out.rumour : rumour;
    return { ...out.scene, due: { people: now.cast.map((id) => ({ id, by: moves(id) ? out.by[id] : 0 })), faction: out.faction,
      rumour: tell && said(line) ? line.trim() : null, end: true,
      // Out of the talk as it is stored: the copy in this window may be from before a turn, or from before it was taken back.
      secrets: secretsIn(now, learned) } };
  }, act);
  if (refused) return { scene: over, refused, gone: [] };
  return over.due ? writeDown(over, social) : { scene: over, refused: null, gone: [] };
}
