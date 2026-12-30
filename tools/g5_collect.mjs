/**
 * The G5 collector: what foundry-gym/contracts/G5-artifacts.md promises, with its amendments.
 *
 *     GYM_RUN_DIR=<run folder> node tools/g5_collect.mjs
 *
 * It imports the modules a browser loads from app/, asks them the fixed cases
 * written below, and writes what the app answered into the run folder. What
 * the server says comes from tools/g5_collect.py, which this starts. No case
 * is drawn at random.
 *
 * NO ANSWER COMES FROM HERE. A case is built to ask something (a margin of
 * just 5, a token that fits), and to build it the numbers of the rules have to
 * be known: `aimOf()` below. What it works out chooses the dice and is counted
 * by the floors at the end. It is never written as an answer, and never held
 * against one: that is the lane's.
 *
 * G5_BREAK=turn|token|reply|band|leak|end breaks one thing on purpose, between
 * the case and the shipped code or between the code and the file, so a lane can
 * be seen to fail. Such a run is never a counted run.
 *
 * WHAT THE APP ANSWERS NEVER STOPS A RUN. A shipped function that throws, or
 * gives nothing, is a row that says so in `app_error`, with null where the
 * answer should stand. Only a function that is not there, fewer cases than the
 * contract says, or a file that cannot be read or written, writes no manifest
 * and ends with an error.
 */

import { readFile, stat, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { closeSync, mkdtempSync, openSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const APP = pathToFileURL(`${ROOT}/app/`).href;
const BREAKS = ['turn', 'token', 'reply', 'band', 'leak', 'end'];
const BREAK = process.env.G5_BREAK || null;
const RUN = process.env.GYM_RUN_DIR;

/** The run ends here, before anything is on disk. */
const fail = (what, code = 1) => {
  console.error(`g5_collect: ${what}. Nothing was written.`);
  process.exit(code);
};
if (BREAK && !BREAKS.includes(BREAK)) fail(`G5_BREAK is "${BREAK}". It may be one of: ${BREAKS.join(', ')}`, 2);
if (!RUN || !(await stat(RUN).catch(() => null))?.isDirectory()) fail('GYM_RUN_DIR does not name a folder', 2);

/* The app reads its own data with fetch(), and node's fetch opens no file. */
const netFetch = globalThis.fetch;
globalThis.fetch = async (url, opts) => {
  const address = String(url?.url || url);
  if (!address.startsWith('file:')) return netFetch(url, opts);
  try {
    const text = await readFile(fileURLToPath(address), 'utf8');
    return { ok: true, status: 200, json: async () => JSON.parse(text), text: async () => text };
  } catch {
    return { ok: false, status: 404, json: async () => { throw new Error('not found'); }, text: async () => '' };
  }
};

const started = new Date().toISOString();
const copy = (x) => JSON.parse(JSON.stringify(x));
const num = (prefix, n, wide = 3) => `${prefix}${String(n + 1).padStart(wide, '0')}`;
const rules = Object.assign({}, ...await Promise.all(['social.json', 'social-dm.json'].map((name) => readFile(path.join(ROOT, 'app/data', name), 'utf8')
  .then(JSON.parse).catch((err) => fail(`app/data/${name} cannot be read: ${err.message}`)))));
const version = await readFile(path.join(ROOT, 'VERSION'), 'utf8').catch((err) => fail(`VERSION cannot be read: ${err.message}`));

/** A module of the app, with the functions this run asks. One that is not there ends the run. */
async function load(rel, ...names) {
  let mod;
  try { mod = await import(APP + rel); } catch (err) { return fail(`${rel} could not be read: ${err.message}`); }
  const missing = names.filter((n) => typeof mod[n] !== 'function');
  return missing.length ? fail(`${rel} has no ${missing.join('(), ')}()`) : mod;
}
const social = await load('core/social.js', 'tagsOf', 'openScene', 'preview', 'playTurn', 'byHand', 'catchClaim', 'takeBack',
  'rankReplies', 'strongest', 'cueFor', 'endOf', 'settlePerson');
const { handOf } = await load('core/scenes.js', 'handOf');
const { openThreads } = await load('core/events.js', 'openThreads');
const { playScene } = await load('sim/social.js', 'playScene');

const files = {};
/** The cases of each file, in the order of its rows, for the checks at the end: { asks }. Never written. */
const built = {};

/* ------------------------------------------------------------------ */
/* asking the app                                                      */
/* ------------------------------------------------------------------ */

/** What a function gave. Null can be an answer; nothing at all cannot. */
function given(name, x) {
  if (x === undefined || Number.isNaN(x)) throw new Error(`${name} gave nothing`);
  return x;
}
/** An answer as JSON has it, and never one that JSON would leave out without a word. */
const said = (name, x) => copy(given(name, x));
/** What a function of that name answers; what it throws has the name in front. */
function ask(name, fn) {
  try { return given(`${name}()`, fn()); } catch (err) {
    throw new Error(String(err?.message || err).startsWith(name) ? err.message : `${name}(): ${err?.message || err}`);
  }
}
/** What `fn` answers, or `none` with what was thrown. */
function answered(none, fn) {
  try { return fn(); } catch (err) { return { ...none, app_error: String(err?.message || err) }; }
}
const nothing = (...names) => Object.fromEntries(names.map((n) => [n, null]));

/** One file: its cases, each { asks, ... }, and the row of each. */
function rowsOf(file, prefix, cases, row, wide = 3) {
  built[file] = cases;
  files[file] = cases.map((c, n) => ({ id: num(prefix, n, wide), ...row(c, n) }));
}

/** The next of a list each time it is asked, round and round. Lists of different lengths meet in every way. */
function round(list) {
  let i = -1;
  return () => { i += 1; return list[i % list.length]; };
}

/* ------------------------------------------------------------------ */
/* people and scenes                                                   */
/* ------------------------------------------------------------------ */

const WAYS = ['appeal', 'bargain', 'threaten', 'deceive', 'evidence'];
const MANNERS = ['guarded', 'sincere', 'pressing'];
const FINDS = ['motivation', 'pitfall', 'objection'];
const KINDS = Object.keys(rules.archetypes);
const TOKENS = ['evidence', 'favour', 'secret', 'force', 'prep'];

const MOVES_THEM = { appeal: 'The children of the lower street', bargain: 'A stall of their own by spring', threaten: 'Keeping what little they have left',
  deceive: 'A story grander than their own', evidence: 'Knowing what sank the ferry' };
const STOPS_THEM = { appeal: 'Being wept at', bargain: 'A purse put on the table', threaten: 'A hand on a hilt', deceive: 'Being taken for a fool', evidence: 'Papers waved under their nose' };
const SAYINGS = [
  { text: 'The toll was paid once, and nobody believed me.', tags: ['money'] },
  { text: 'There are eyes on this door after dark.', tags: ['safety', 'secrecy'] },
  { text: 'I swore on my mother\'s grave.', tags: ['honour', 'family'] },
  { text: 'The magistrate would have my licence.', tags: ['law', 'power'] },
  { text: 'The temple keeps a list of who asks.', tags: ['faith', 'truth'] },
];

/** "appeal+ bargain": what moves or stops them, a plus on what was found out. */
const wants = (words, letter, texts) => words.split(' ').filter(Boolean).map((w, i) => ({
  id: `${letter}${i + 1}`, text: texts[w.replace('+', '')], approach: w.replace('+', ''), found: w.endsWith('+') }));

function person({ name = 'Tamsin Reed', kind = 'keeper', int = 12, t = 0, r = 0, f = 0, a = 0, doubt = 0, start = null, moves = '', stops = '', gates = [], reply = null } = {}) {
  return { name, archetype: kind, int, trust: t, respect: r, fear: f, affection: a, suspicion: doubt, start: start ?? Math.min(5, Math.max(-5, t + a)),
    motivations: wants(moves, 'm', MOVES_THEM), pitfalls: wants(stops, 'p', STOPS_THEM),
    gates: gates.map(([axis, at, open = false], i) => ({ id: `g${i + 1}`, axis, at, text: 'names the one who paid them', open })), reply };
}

/** "s" is an objection that stands, "h" one held back, "a" one that was answered. */
const sayings = (marks, from = 0) => [...marks].map((m, i) => ({ id: `o${i + 1}`, ...copy(SAYINGS[(from + i) % SAYINGS.length]), shown: m !== 'h', answered: m === 'a' }));

function scene(id, { speaker = 'npc-a', people, interest = 2, patience = 3, flat = false, simple = false, state = 'live', helped = false, marks = 'sh', from = 0,
  facts = [], claims = [], turns = [], ...more }) {
  return { id, title: 'The toll at the bridge', campaignId: 'camp-g5', state, cast: Object.keys(people), speaker, interest, patience, flat, simple, showInterest: false, helped,
    objections: sayings(marks, from), people, facts, claims, turns, liveAt: '2026-12-01T19:00:00.000Z', sessionId: null, ...more };
}

/** A line of the talk that was written before the case begins. */
const oldLine = (n, more = {}) => ({ n, heroId: 'hero-b', approach: 'appeal', stance: 'sincere', result: 'lost', dc: 15, total: 11, token: null, moveId: null, replies: {}, ...more });
const token = (id, kind, text, tags, answers = null) => ({ id, kind, text, tags, answers });
const move = (more = {}) => ({ id: null, heroId: 'hero-a', approach: 'appeal', stance: 'sincere', find: null, token: null, help: false, claim: null, lean: null, attitude: null, ...more });

/* ------------------------------------------------------------------ */
/* what a turn is built to ask                                         */
/* ------------------------------------------------------------------ */

/** What each thing in a case is put there to do to the DC. */
const WORTH = { suspicion: null, guarded: -2, objection: 2, motivation: -5, stumbled: -2, pitfall: 2, token: -2 };

/**
 * What a move in this scene is built to meet, from what was put in: the DC it
 * aims at, and the words the floors count. The dice of a case are chosen by it.
 */
function aimOf(s, m) {
  const who = s.people[s.speaker];
  const probe = m.approach === 'probe';
  const attitude = m.attitude || (who.trust + who.affection >= 3 ? 'friendly' : who.trust + who.affection <= -3 ? 'hostile' : 'indifferent');
  const up = attitude === 'friendly' || m.help || (m.lean?.up.length || 0) > 0;
  const down = attitude === 'hostile' || (m.lean?.down.length || 0) > 0;
  const mode = up === down ? 'flat' : up ? 'advantage' : 'disadvantage';
  const whys = [];
  if (!s.simple) {
    const same = who.motivations.filter((x) => x.approach === m.approach);
    if (who.suspicion) whys.push('suspicion');
    if (probe && m.stance === 'guarded') whys.push('guarded');
    if (!probe && s.objections.some((o) => o.shown && !o.answered)) whys.push('objection');
    if (!probe && same.some((x) => x.found)) whys.push('motivation');
    else if (!probe && same.length) whys.push('stumbled');
    else if (!probe && who.pitfalls.some((x) => x.approach === m.approach)) whys.push('pitfall');
    if (m.token) whys.push('token');
  }
  const base = s.flat ? 15 : Math.max(15, who.int);
  return { attitude, mode, whys, dc: whys.reduce((sum, w) => sum + (w === 'suspicion' ? who.suspicion : WORTH[w]), base) };
}

const skillNext = round([5, 2, 7, 3, 9, 4, 11]);
const otherNext = round([4, 13, 17, 8, 2, 19, 11]);
/** Dice that come to `margin` over the DC the case aims at. */
function diceFor({ dc, mode }, margin, { added = 0, typed = false } = {}) {
  const total = dc + margin;
  if (typed) return { dice: [1, 20], skill: 5, total, added };
  let skill = skillNext();
  const nat = Math.min(20, Math.max(1, total - added - skill));
  skill = total - added - nat;
  let other = otherNext();
  if (mode === 'advantage') other = Math.min(other, nat);
  if (mode === 'disadvantage') other = Math.max(other, nat);
  // The die that counts stands first in a flat roll, and by turns first or second in the others.
  return { dice: mode !== 'flat' && other % 2 ? [other, nat] : [nat, other], skill, total: null, added };
}

function turnCases() {
  const out = [];
  const kindNext = round([...KINDS, ...KINDS.slice(1), KINDS[0]]);
  const wayNext = round(WAYS);
  const lineNext = round([null, 'ev-1', null, 'ev-2', 'ev-3']);
  const replyNext = round([null, 'ask', null, 'offer', 'object', null, 'stall']);

  /**
   * One case. `aim` is `{ margin, added, typed }` for a roll, or the dice themselves; `words` are
   * what it is built to ask besides what follows from the scene and the move.
   */
  function add({ who = {}, others = {}, at = {}, m = {}, aim = null, dice = null, refused = null, fits = false }, ...words) {
    const id = `scn-t${out.length + 1}`;
    const kind = who.kind || kindNext();
    const people = { 'npc-a': person({ reply: replyNext(), ...who, kind }), ...Object.fromEntries(Object.entries(others).map(([k, v]) => [k, person({ name: 'Brother Hale', ...v })])) };
    const s = scene(id, { people, ...at });
    const asked = move({ id: lineNext(), ...m });
    const speaker = s.people[s.speaker];
    const a = aimOf(s, asked);
    const asks = [asked.approach, asked.stance, ...words, asked.id ? 'a line id' : 'no line id'];
    if (Object.values(s.people).some((p) => p.reply)) asks.push('a reply before');
    if (s.turns.length) asks.push('turns before');
    if (Object.keys(s.people).length > 1) asks.push('two or three people');
    if (WAYS.includes(asked.approach)) asks.push(`${speaker.archetype} ${asked.approach}`);
    if (refused) {
      asks.push(`refused ${refused}`);
      out.push({ scene: s, move: asked, dice: dice || diceFor(a, 1), asks });
      return;
    }
    if (fits) {
      asks.push('token', ...(s.interest >= 3 ? ['token at 3', ...(s.objections.some((o) => !o.shown) ? ['token at 3, one held back'] : [])] : []),
        ...(aim?.typed ? ['token, typed'] : []));
      out.push({ scene: s, move: asked, dice: aim?.typed ? { dice: [1, 1], skill: 0, total: 14, added: 0 } : { dice: [1, 1], skill: 0, total: null, added: 0 }, asks });
      return;
    }
    const { margin, added = 0, typed = false } = aim;
    const plain = asked.approach === 'probe' || s.simple;
    const won = margin >= 0;
    const result = plain || (asked.stance === 'guarded' && margin >= 5) || Math.abs(margin) < 5 ? (won ? 'won' : 'lost') : won ? 'won5' : 'lost5';
    asks.push(result, a.mode, ...a.whys);
    if (typed) asks.push('typed', ...(added ? ['added beside typed'] : []));
    if ([5, -5, 0, -1].includes(margin)) asks.push(`margin ${margin}`);
    if (asked.approach === 'deceive' && !won && !s.simple) asks.push('failed lie', ...(asked.stance === 'guarded' ? ['failed lie, guarded'] : []));
    if (asked.stance === 'pressing' && won && a.whys.includes('motivation')) asks.push('presses a known one');
    if (s.objections.filter((o) => o.shown && !o.answered).length > 1) asks.push('two stand');
    if (speaker.motivations.filter((x) => x.approach === asked.approach).length > 1) asks.push('two share', ...(a.whys.includes('motivation') ? ['two share, one found'] : []));
    if (s.simple) asks.push('simple', ...(asked.stance === 'sincere' ? [] : ['simple, another manner']),
      ...(asked.claim ? ['simple claim', ...(won ? ['simple claim, won'] : [])] : []));
    const [up, down] = [asked.lean?.up.length > 0, asked.lean?.down.length > 0];
    if (up || down) asks.push(up && down ? 'lean both' : up ? 'lean up' : 'lean down', ...(asked.approach === 'probe' ? ['probe, lean'] : []));
    if (up && down && (asked.help || a.attitude === 'friendly')) asks.push('lean both and more');
    if (down && asked.help && a.attitude === 'hostile') asks.push('hostile, down, help');
    if (added && !typed) {
      const without = margin - added;
      const zone = (x) => (x >= 5 ? 3 : x >= 0 ? 2 : x > -5 ? 1 : 0);
      asks.push('added', ...(added < 0 ? ['added below 0'] : []), ...(zone(without) !== zone(margin) && !plain && asked.stance !== 'guarded' ? ['added counts'] : []));
    }
    if (asked.attitude) asks.push('attitude', ...(speaker.trust + speaker.affection <= -3 ? ['attitude over hostile'] : []));
    out.push({ scene: s, move: asked, dice: diceFor(a, margin, { added, typed }), asks });
  }

  // Every kind of person, every way, every result: 120.
  const mannerNext = round(MANNERS);
  const lateNext = round(['sincere', 'pressing']);
  const metNext = round(['', 'known', 'fresh', 'stops', 'known', 'both']);
  const marksNext = round(['sh', 's', 'h', 'ssh', 'ah', 'sh', 'shh', 'as']);
  const doubtNext = round([0, 0, 1, 0, 2, 0, 0, 3, 0, 1, 0]);
  const intNext = round([10, 15, 16, 8, 18, 12, 17, 14, 15]);
  const clockNext = round([[2, 3], [1, 3], [3, 2], [2, 2], [0, 4], [3, 3], [4, 2], [2, 5], [1, 1], [2, 1], [3, 1], [4, 4], [2, 3]]);
  const feelNext = round([{}, { t: 1 }, { r: 2, f: 1 }, { a: -1, t: -1 }, { f: 3 }, { t: 2, a: 1 }, { r: -2 }, { t: -2, a: -1 }, { a: 2 }, { t: -1, f: -2 }, { r: 1, a: 1 }, {}, { f: 1 }, { t: 1, r: -1 }, {}]);
  const flatNext = round([false, false, false, true, false, false, false]);
  const linesNext = round([[], [], [oldLine(1)], [], [oldLine(1), oldLine(2, { result: 'won', total: 17 })]]);
  const marginNext = { won5: round([5, 8, 5, 11]), won: round([0, 2, 4, 0, 1]), lost: round([-1, -3, -4, -1]), lost5: round([-5, -9, -5, -7]) };
  /** What of `way` this person has: a motivation known or not, or a pitfall. Another way has the rest. */
  const met = (what, way) => {
    const other = WAYS[(WAYS.indexOf(way) + 2) % 5];
    return { known: { moves: `${way}+`, stops: other }, fresh: { moves: way, stops: `${other}+` }, stops: { moves: `${other}+`, stops: way },
      both: { moves: way, stops: way }, '': { moves: other, stops: '' } }[what];
  };
  for (const kind of KINDS) {
    for (const way of WAYS) {
      for (const result of ['won5', 'won', 'lost', 'lost5']) {
        const [interest, patience] = clockNext();
        add({ who: { kind, int: intNext(), doubt: doubtNext(), ...feelNext(), ...met(metNext(), way) }, at: { interest, patience, marks: marksNext(), flat: flatNext(), turns: linesNext() },
          m: { approach: way, stance: result === 'won5' ? lateNext() : mannerNext(), claim: way === 'deceive' && interest % 2 === 0 ? 'We were sent by the harbour master.' : null },
          aim: { margin: marginNext[result]() } });
      }
    }
  }
  // Pressing on what they are known to care about.
  for (const margin of [0, 5, 2, 9, 0, 5, 3, 6, 1, 12, 4, 5]) {
    const way = wayNext();
    add({ who: met('known', way), at: { interest: margin % 4, marks: marksNext(), patience: 2 + (margin % 3) }, m: { approach: way, stance: 'pressing' }, aim: { margin } });
  }
  // The Probe: each thing it can be after, found or not, in each manner.
  const leanNext = round([null, { up: ['Enhance Ability'], down: [] }, null, null, { up: [], down: ['Frightened'] }, null, null, null, { up: ['Guiding light'], down: ['Poisoned'] }]);
  for (const find of FINDS) {
    for (const margin of [0, -1, 5, -5]) {
      for (const stance of ['guarded', 'sincere', 'pressing', 'guarded']) {
        add({ who: { moves: 'evidence+ appeal deceive', stops: 'threaten', doubt: doubtNext(), int: intNext(), ...feelNext() }, at: { marks: ['sh', 'hh', 'ahh'][FINDS.indexOf(find)], patience: 2 + (margin === 0) },
          m: { approach: 'probe', stance, find, lean: leanNext() }, aim: { margin } });
      }
    }
  }

  // Tokens that fit: by their tags, at every Interest.
  const kinds = round(TOKENS);
  const said3 = ['A ledger with two columns', 'The ring their brother pawned', 'What the ferryman saw', 'Six bandits, bound and walking', 'A letter kept for this'];
  const words = round(said3);
  let t = 0;
  const tk = (tags, answers = null) => { t += 1; return token(`tok-${t}`, kinds(), words(), tags, answers); };
  for (const interest of [0, 1, 2, 3, 4]) {
    for (const marks of ['sh', 's', 'ssh', 'shh', 'ahsh']) {
      add({ who: { ...feelNext(), moves: 'appeal', stops: 'bargain' }, at: { interest, patience: 1 + (interest % 3), marks }, fits: true,
        m: { approach: wayNext(), stance: mannerNext(), token: tk(marks === 'ahsh' ? ['honour'] : ['law', marks === 'ssh' ? 'safety' : 'money']) } });
    }
  }
  // The DM's word over the tags, both ways.
  for (const kind of KINDS.slice(0, 4)) add({ who: { kind }, at: { marks: 'ssh' }, fits: true, m: { token: tk(['money'], 'o2') } }, 'overruled');
  for (const kind of KINDS.slice(2, 5)) add({ who: { kind }, at: { marks: 'sh', interest: 3 }, fits: true, m: { token: tk(['faith'], 'o1') } }, 'overruled');
  for (const margin of [0, 5, -1]) add({ at: { marks: 'sh' }, m: { approach: wayNext(), token: tk(['money'], false) }, aim: { margin } }, 'overruled');
  for (const margin of [2, -5]) add({ at: { marks: 'sh' }, m: { approach: wayNext(), token: tk(['money'], 'o2') }, aim: { margin } }, 'overruled');
  // Real dice were typed before the token was seen to fit.
  for (const marks of ['s', 'sh', 'ssh']) add({ at: { marks }, fits: true, aim: { typed: true }, m: { approach: wayNext(), token: tk(['money']) } });
  // A token opens a gate.
  add({ who: { f: 1, gates: [['fear', 2]] }, fits: true, m: { token: token('tok-g1', 'secret', 'Who holds the lease', ['money']) } }, 'gate opens', 'gate by a token');
  add({ who: { r: 2, gates: [['respect', 3], ['fear', 1]] }, fits: true, m: { token: token('tok-g2', 'favour', 'The roof mended in the rain', ['money']) } }, 'gate opens', 'gate by a token');
  add({ who: { f: 3, gates: [['fear', 4]] }, fits: true, m: { token: token('tok-g3', 'force', 'The wolves of the pass', ['money']) } }, 'gate opens', 'gate by a token');
  add({ who: { r: 4, gates: [['respect', 5]] }, fits: true, at: { interest: 3 }, m: { token: token('tok-g4', 'evidence', 'The harbour book', ['money']) } }, 'gate opens', 'gate by a token');
  // One that fits nothing is spent on the roll.
  for (const margin of [0, 5, -1, -5, 3, 9, -2, -8, 0, 5, -1, -5]) add({ at: { marks: marksNext() }, m: { approach: wayNext(), stance: margin >= 5 ? 'sincere' : mannerNext(), token: tk(['duty']) }, aim: { margin } });

  // Refused, each word four times.
  const no = (refused, spec, ...more) => add({ ...spec, refused }, ...more);
  for (const state of ['ready', 'done', 'ready', 'done']) no('not_live', { at: { state }, m: { approach: wayNext() } });
  for (const [interest, patience] of [[5, 2], [2, 0], [5, 0], [5, 3]]) no('over', { at: { interest, patience }, m: { approach: wayNext() } });
  for (const approach of ['beg', '', 'Appeal']) no('approach', { m: { approach } });
  no('approach', { at: { simple: true, interest: 3, patience: 1, marks: '' }, m: { approach: 'probe', find: 'motivation' } });
  for (const stance of ['loud', '', 'Pressing', 'calm']) no('stance', { m: { approach: wayNext(), stance } });
  for (const find of [null, 'secret', '', 'motivations']) no('find', { m: { approach: 'probe', find } });
  no('nothing_left', { who: { moves: 'appeal+' }, m: { approach: 'probe', find: 'motivation' } });
  no('nothing_left', { who: { moves: 'appeal' }, m: { approach: 'probe', find: 'pitfall' } });
  no('nothing_left', { who: { stops: 'bargain+ threaten+' }, m: { approach: 'probe', stance: 'guarded', find: 'pitfall' } });
  no('nothing_left', { at: { marks: 'sa' }, m: { approach: 'probe', stance: 'guarded', find: 'objection' } });
  for (const find of ['motivation', 'pitfall', 'objection', 'motivation']) no('token_on_probe', { who: { moves: 'appeal', stops: 'bargain' }, m: { approach: 'probe', find, token: tk(['money']) } });
  const spent = (id, result) => [oldLine(1, { result, token: { id, kind: 'secret', text: 'Who paid the piper' } }), oldLine(2)];
  for (const [result, heroId] of [['token', 'hero-a'], ['token', 'hero-b'], ['won', 'hero-a'], ['lost5', 'hero-b']]) {
    no('token_spent', { at: { turns: spent('tok-x', result) }, m: { heroId, approach: wayNext(), token: token('tok-x', 'secret', 'Who paid the piper', ['money']) } },
      ...(result === 'token' ? [] : ['spent and had not fitted']));
  }
  for (const stance of [...MANNERS, 'sincere']) no('help_spent', { at: { helped: true }, m: { approach: wayNext(), stance, help: true } });
  for (const dice of [{ dice: [0, 12], skill: 5, total: null, added: 0 }, { dice: [7, 21], skill: 5, total: null, added: 0 }, { dice: [7, 9], skill: 2.5, total: null, added: 0 },
    { dice: [7, 9], skill: 5, total: 14.5, added: 0 }, { dice: [7, 9], skill: 5, total: null, added: 1.5 }, { dice: [7.5, 9], skill: 5, total: null, added: null }]) no('dice', { m: { approach: wayNext() }, dice });

  // For and against the roll.
  const upNext = round([['Enhance Ability'], ['Bless of the hall', 'Enhance Ability'], ['The old song']]);
  const downNext = round([['Frightened'], ['Poisoned'], ['Frightened', 'Poisoned']]);
  const marginAny = round([0, -1, 5, -5, 2, -3, 7, -6]);
  for (let i = 0; i < 16; i += 1) add({ who: feelNext(), m: { approach: wayNext(), stance: mannerNext(), lean: { up: upNext(), down: [] } }, aim: { margin: marginAny() } });
  for (let i = 0; i < 16; i += 1) add({ who: feelNext(), m: { approach: wayNext(), stance: mannerNext(), lean: { up: [], down: downNext() } }, aim: { margin: marginAny() } });
  for (let i = 0; i < 12; i += 1) {
    add({ who: i % 4 === 1 ? { t: 2, a: 2 } : i % 4 === 3 ? { t: -3 } : {}, m: { approach: wayNext(), stance: mannerNext(), lean: { up: upNext(), down: downNext() }, help: i % 4 === 0 }, aim: { margin: marginAny() } });
  }
  for (let i = 0; i < 8; i += 1) add({ who: { t: -2, a: -1 - (i % 3) }, m: { approach: wayNext(), stance: mannerNext(), lean: { up: [], down: downNext() }, help: true }, aim: { margin: marginAny() } });
  for (let i = 0; i < 6; i += 1) add({ who: { t: 2 + (i % 2), a: 1 }, m: { approach: wayNext(), help: i % 3 === 0 }, aim: { margin: marginAny() } });
  for (let i = 0; i < 6; i += 1) add({ who: { t: -3 + (i % 2), a: -1 }, m: { approach: wayNext(), help: i % 3 === 0 }, aim: { margin: marginAny() } });
  // What other dice added, and what was thrown for real.
  for (const [added, margin] of [[3, 0], [4, 5], [1, 0], [2, -4], [4, 1], [3, 7], [-2, -1], [-3, -5], [-1, 2], [-4, 0], [2, 5], [4, 0], [1, -2]]) add({ m: { approach: wayNext(), added }, aim: { margin, added } });
  for (const [added, margin] of [[3, 0], [4, -1], [-2, 5], [2, -5], [1, 4]]) add({ m: { approach: wayNext() }, aim: { margin, added, typed: true } });
  for (const margin of [0, 5, -1, -5, 4, -4, 0, 5, -1, -5, 12]) add({ who: feelNext(), at: { marks: marksNext() }, m: { approach: wayNext(), stance: margin >= 5 ? 'pressing' : mannerNext() }, aim: { margin, typed: true } });
  for (const [stance, margin] of [['guarded', 0], ['pressing', -1]]) add({ who: { moves: 'appeal' }, m: { approach: 'probe', stance, find: 'motivation' }, aim: { margin, typed: true } });
  // The DM's word for how they stand to this hero.
  for (const [who, attitude] of [[{ t: -3 }, 'friendly'], [{ t: -4, a: -1 }, 'indifferent'], [{ a: -3 }, 'friendly'], [{ t: -3 }, 'indifferent'], [{}, 'friendly'], [{ t: 4 }, 'hostile'], [{ t: 3 }, 'indifferent'], [{}, 'hostile']]) {
    add({ who, m: { approach: wayNext(), attitude }, aim: { margin: marginAny() } });
  }

  // The clocks run out.
  for (const [interest, patience, stance, margin, marks, moves] of [[4, 2, 'sincere', 0, 's', ''], [4, 3, 'sincere', 5, 'h', ''], [3, 2, 'pressing', 1, 's', 'appeal+'], [4, 1, 'guarded', 2, 'sh', ''], [2, 1, 'sincere', -1, 'sh', ''],
    [2, 1, 'guarded', -5, 'sh', ''], [3, 2, 'pressing', -2, 's', ''], [1, 1, 'sincere', -6, 's', ''], [4, 1, 'pressing', 0, '', 'appeal+'], [2, 1, 'sincere', 3, 'sh', ''], [3, 1, 'sincere', 4, 'sa', ''], [3, 3, 'pressing', 6, 'sh', 'appeal+']]) {
    add({ who: { moves }, at: { interest, patience, marks }, m: { stance }, aim: { margin } }, 'over after');
  }
  // Held at the end of a clock or a feeling.
  add({ who: { kind: 'survivor', f: 4 }, m: { approach: 'threaten' }, aim: { margin: 1 } }, 'held');
  add({ who: { kind: 'keeper', r: 5 }, m: { approach: 'bargain' }, aim: { margin: 0 } }, 'held');
  add({ who: { kind: 'survivor', t: -4 }, m: { approach: 'threaten' }, aim: { margin: -2 } }, 'held');
  add({ who: { kind: 'keeper', doubt: 4 }, m: { approach: 'deceive' }, aim: { margin: -1 } }, 'held');
  add({ who: { kind: 'official', doubt: 5 }, m: { approach: 'deceive', stance: 'pressing' }, aim: { margin: -5 } }, 'held');
  add({ at: { interest: 0, marks: 's' }, m: { approach: 'evidence' }, aim: { margin: -5 } }, 'held');
  add({ at: { patience: 1 }, m: { stance: 'pressing' }, aim: { margin: -1 } }, 'held', 'over after');
  add({ who: { moves: 'bargain+' }, at: { interest: 4 }, m: { approach: 'bargain', stance: 'pressing' }, aim: { margin: 1 } }, 'held', 'over after');
  add({ who: { kind: 'keeper', a: 4 }, m: { approach: 'appeal' }, aim: { margin: 2 } }, 'held');
  // Gates, by a roll, after a Probe, and in a scene of one roll.
  for (const [kind, who, gate, way, stance, margin] of [['keeper', { f: 2 }, ['fear', 3], 'threaten', 'sincere', 0], ['survivor', { t: 1 }, ['trust', 3], 'appeal', 'sincere', 1], ['oathkeeper', { t: -1 }, ['trust', -3], 'threaten', 'guarded', -1],
    ['scholar', {}, ['affection', 2], 'evidence', 'sincere', 2], ['ringleader', {}, ['suspicion', 2], 'deceive', 'sincere', -1], ['official', { r: -2 }, ['respect', -3], 'evidence', 'pressing', -4], ['official', { f: 1 }, ['fear', 3], 'threaten', 'pressing', 4]]) {
    add({ who: { kind, ...who, gates: [gate, ['respect', 5]] }, m: { approach: way, stance }, aim: { margin } }, 'gate opens');
  }
  add({ who: { f: 2, gates: [['fear', 3], ['fear', 5, true]] }, m: { approach: 'bargain' }, aim: { margin: 0 } });
  for (const margin of [0, -1]) add({ who: { f: 4, moves: 'appeal', gates: [['fear', 3]] }, m: { approach: 'probe', find: 'motivation' }, aim: { margin } }, 'gate opens', 'gate after a Probe');
  for (const margin of [0, -1, 5]) add({ who: { f: 4, gates: [['fear', 3]] }, at: { simple: true, interest: 3, patience: 1, marks: '' }, m: { approach: wayNext() }, aim: { margin } }, 'gate opens', 'gate in a simple scene');
  // Two or three people, and only one of them is rolled against.
  for (const [i, margin] of [0, 5, -1, -5, 2, -3, 6, -7, 4, -4].entries()) {
    add({ who: { t: 1, reply: 'ask' }, others: { 'npc-b': { kind: KINDS[i % 6], f: i % 4, moves: 'appeal', gates: [['fear', 1]] }, ...(i % 2 ? { 'npc-c': { name: 'Ode Marrow', kind: KINDS[(i + 3) % 6], a: -(i % 3) } } : {}) },
      at: { speaker: i % 3 === 2 ? 'npc-b' : 'npc-a', marks: marksNext() }, m: { approach: wayNext() }, aim: { margin } });
  }
  // Two things that move them the same way.
  for (const [moves, margin, stance] of [['appeal appeal+', 0, 'sincere'], ['appeal+ appeal', 5, 'pressing'], ['appeal appeal', 0, 'sincere'], ['appeal appeal', -1, 'pressing'], ['appeal appeal+ appeal', -5, 'guarded'],
    ['appeal appeal', 5, 'sincere'], ['appeal+ appeal+', -1, 'sincere'], ['appeal appeal evidence+', 2, 'guarded']]) add({ who: { moves, stops: 'appeal bargain', int: 15 }, m: { stance }, aim: { margin } });
  for (const margin of [0, -1, 6, -6]) add({ at: { marks: 'sssh' }, m: { approach: wayNext() }, aim: { margin } });
  // One roll decides, and nothing else counts.
  const plain = (who, m, margin) => add({ who, at: { simple: true, interest: 3, patience: 1, marks: '' }, m, aim: { margin } });
  for (const [stance, margin] of [['pressing', 0], ['guarded', -1], ['pressing', 5], ['guarded', 7], ['pressing', -5], ['sincere', 0], ['sincere', -6]]) plain({ doubt: 2, moves: 'appeal+', stops: 'bargain', int: intNext(), ...feelNext() }, { approach: wayNext(), stance }, margin);
  for (const margin of [0, 3, 6, -1, -5, 1]) plain({ kind: kindNext() }, { approach: 'deceive', claim: 'The bridge is ours by right.' }, margin);
  plain({}, { approach: 'evidence', token: tk(['money']) }, 0);
  plain({ t: 3 }, { approach: 'threaten', help: true, lean: { up: [], down: ['Poisoned'] } }, 2);
  // They would say the same again, but for having just said it.
  for (const [i, kind] of ['keeper', 'scholar', 'ringleader', 'keeper', 'scholar', 'ringleader'].entries()) {
    add({ who: { kind, t: 2, reply: 'ask' }, at: { interest: 2 + (i % 2), marks: 'h', patience: 3 }, m: { approach: 'deceive', stance: 'guarded' }, aim: { margin: -1 - (i % 3) } }, 'would say it again');
  }
  // An answer to a claim that is kept.
  for (const margin of [0, 5, 2, 8]) add({ at: { marks: marksNext(), turns: linesNext() }, m: { approach: 'deceive', stance: margin > 4 ? 'sincere' : mannerNext(), claim: '  We carry the seal of the guild. ' }, aim: { margin } });
  return out;
}

/** A move and its dice on their way to the app. */
const asAsked = (m, dice) => (BREAK === 'turn' ? [{ ...copy(m), stance: 'sincere' }, { ...copy(dice), dice: [...dice.dice].reverse() }] : [copy(m), copy(dice)]);
const OUT = ['refused', 'result', 'nat', 'total', 'dc', 'base', 'parts', 'mode', 'margin'];
const outOf = (got) => Object.fromEntries(OUT.map((k) => [k, said(`playTurn().${k}`, got[k])]));

function turnRows() {
  rowsOf('turns.jsonl', 'T', turnCases(), (c) => ({ scene: c.scene, move: c.move, dice: c.dice, ...answered(nothing('seen', 'out', 'after', 'again', 'kept'), () => {
    const seen = copy(ask('preview', () => social.preview(copy(c.scene), copy(c.move), rules)));
    const live = copy(c.scene);
    const before = JSON.stringify(live);
    const got = ask('playTurn', () => social.playTurn(live, ...asAsked(c.move, c.dice), rules));
    const kept = JSON.stringify(live) === before;
    const twice = ask('playTurn', () => social.playTurn(copy(c.scene), ...asAsked(c.move, c.dice), rules));
    return { seen, out: outOf(got), after: said('playTurn().scene', got.scene), again: JSON.stringify(twice) === JSON.stringify(got), kept };
  }) }));
}

/* ------------------------------------------------------------------ */
/* simple.jsonl                                                        */
/* ------------------------------------------------------------------ */

function simpleRows() {
  const cases = [];
  const STANDS = { friendly: { t: 3 }, indifferent: { t: 1 }, hostile: { a: -3 } };
  const add = (attitude, int, skill, help, lean = null, flat = false) => {
    const [up, down] = [lean?.up.length > 0, lean?.down.length > 0];
    cases.push({ scene: scene(`scn-s${cases.length + 1}`, { people: { 'npc-a': person({ kind: KINDS[cases.length % 6], int, ...STANDS[attitude] }) }, simple: true, interest: 3, patience: 1, marks: '', flat }), skill, help, lean,
      asks: [`${attitude}${help ? ', help' : ''}`, int > 15 ? 'over 15' : '15 or less', `skill ${skill}`, ...(flat && int > 15 ? ['flat over 15'] : []), ...(up || down ? ['lean', up && down ? 'lean both' : up ? 'lean up' : 'lean down'] : [])] });
  };
  const skills = round([-1, 5, 2, 20, 0, 7, 11, 3, 14, 9, 17]);
  for (const attitude of Object.keys(STANDS)) for (const help of [false, true]) for (const int of [10, 15, 16, 20]) for (const _ of [1, 2]) add(attitude, int, skills(), help);
  add('indifferent', 18, 5, false, null, true);
  add('friendly', 20, 3, true, null, true);
  for (const attitude of Object.keys(STANDS)) {
    add(attitude, 12, 5, false, { up: ['Enhance Ability'], down: [] });
    add(attitude, 17, 6, false, { up: [], down: ['Poisoned'] });
    add(attitude, 15, 4, attitude === 'hostile', { up: ['The old song'], down: ['Frightened'] });
  }
  rowsOf('simple.jsonl', 'S', cases, ({ scene: s, skill, help, lean }) => ({ scene: s, skill, help, lean, ...answered(nothing('wins'), () => {
    let wins = 0;
    for (let a = 1; a <= 20; a += 1) {
      for (let b = 1; b <= 20; b += 1) {
        const got = ask('playTurn', () => social.playTurn(copy(s), move({ help, lean: copy(lean) }), { dice: [a, b], skill, total: null, added: 0 }, rules));
        if (got.refused) throw new Error(`playTurn(): a sound roll was refused: ${got.refused}`);
        if (given('playTurn().scene.interest', got.scene?.interest) >= 4) wins += 1;
      }
    }
    return { wins };
  }) }));
}

/* ------------------------------------------------------------------ */
/* hands.jsonl                                                         */
/* ------------------------------------------------------------------ */

function handCases() {
  const cases = [];
  const add = (s, steps, ...words) => {
    const dos = steps.map((x) => x.do);
    cases.push({ scene: { ...s, id: `scn-h${cases.length + 1}` }, steps, asks: [...new Set(dos.map((d) => `do ${d}`)), ...words,
      ...new Set(steps.filter((x) => x.do === 'hand').flatMap((x) => Object.keys(x.change).map((k) => `change ${k}`))),
      ...(steps.length >= 3 ? ['three steps'] : []), ...(steps.length >= 65 && dos.at(-1) === 'back' ? ['long'] : []),
      ...(dos.some((d, i) => d === 'back' && dos[i - 1] === 'turn') ? ['back after a turn'] : []), ...(dos.some((d, i) => d === 'back' && dos[i - 1] === 'set') ? ['back after a set'] : []),
      ...(dos.some((d) => d !== 'catch') ? ['by hand'] : []), ...(dos.includes('catch') ? ['with a catch'] : [])] });
  };
  const hand = (change) => ({ do: 'hand', change });
  const back = { do: 'back' };
  const turn = (m, faces, skill = 5, total = null) => ({ do: 'turn', move: move(m), dice: { dice: faces, skill, total, added: 0 } });
  const caught = (claimId, factId) => ({ do: 'catch', claimId, factId });
  const set = (fields) => ({ do: 'set', fields });
  const one = (who = {}, at = {}) => scene('', { people: { 'npc-a': person({ moves: 'appeal evidence', stops: 'bargain', ...who }) }, ...at });
  const two = (who = {}, other = {}, at = {}) => {
    const b = person({ name: 'Brother Hale', kind: 'oathkeeper', ...other });
    b.motivations = b.motivations.map((x, i) => ({ ...x, id: `b-m${i + 1}` }));
    return scene('', { people: { 'npc-a': person({ moves: 'appeal', stops: 'bargain', ...who }), 'npc-b': b }, ...at });
  };

  // One thing at a time, and both ends of every number.
  for (const change of [{ interest: 1 }, { interest: -4 }, { patience: 2 }, { patience: -1 }, { suspicion: 1 }, { suspicion: -1 }, { suspicion: 7, interest: 9, patience: 9 }]) add(one({ doubt: 1 }), [hand(change)]);
  for (const feel of [{ affection: 1 }, { fear: -1 }, { trust: -7, respect: 6 }]) add(one({ t: 1 }), [hand({ feel }), hand({ feel: { affection: -2 } }), back]);
  add(one({}, { marks: 'shh' }), [hand({ say: 'o3' }), hand({ answer: 'o1' }), back, back], 'refused nothing_before');
  add(one({}, { marks: 'sh' }), [hand({ answer: 'o2' }), hand({ answer: 'o1' })]);
  add(one({}, { marks: 'shh' }), [hand({ say: 'o2', answer: 'o1' })]);
  add(one({}, { marks: 'hhs' }), [hand({ say: 'o1', answer: 'o1', interest: 1 }), back]);
  for (const find of ['m1', 'm2', 'p1']) add(one(), [hand({ find }), turn({ approach: find === 'p1' ? 'bargain' : 'appeal' }, [12, 3]), back], 'find');
  add(one({ f: 2, gates: [['fear', 3], ['suspicion', 2]] }), [hand({ feel: { fear: 1 } }), hand({ suspicion: 2 }), back]);
  add(one({}, { interest: 5 }), [hand({ interest: -2 }), turn({ approach: 'evidence' }, [15, 2])]);
  add(one({}, { patience: 0 }), [turn({}, [15, 2]), hand({ patience: 1 }), turn({}, [15, 2])]);
  // Two people in one change.
  const gate = { f: 2, gates: [['fear', 3]] };
  add(two(gate, { moves: 'evidence' }), [hand({ feel: { fear: 1 }, speaker: 'npc-b', find: 'b-m1' })], 'gate of the one before', 'found in the new one');
  add(two(gate, { moves: 'evidence', f: 5, gates: [['fear', 4]] }), [hand({ feel: { fear: 2 }, speaker: 'npc-b' }), back], 'gate of the one before');
  add(two({ gates: [['suspicion', 1]] }, { moves: 'evidence threaten' }), [hand({ suspicion: 1, speaker: 'npc-b', find: 'b-m2' }), turn({ approach: 'threaten' }, [9, 4])], 'gate of the one before', 'found in the new one');
  add(two(gate, { moves: 'evidence' }), [hand({ feel: { fear: 1 }, speaker: 'npc-b', find: 'm1' })], 'refused change', 'a find another has');
  add(two({}, { moves: 'evidence' }), [hand({ find: 'b-m1' }), hand({ speaker: 'npc-b' }), hand({ find: 'b-m1' })], 'refused change', 'a find another has');
  add(two({}, { moves: 'evidence' }), [hand({ interest: 1, find: 'b-m1' })], 'refused change', 'a find another has');
  // Refused, and nothing of it is done.
  for (const change of [{ interest: 0.5 }, { interest: 1, say: 'o1' }, { answer: 'o9' }, { speaker: 'npc-z' }, { feel: { envy: 1 } }, { patience: 1, find: 'm9' }]) add(one(), [hand(change)], 'refused change');
  for (const state of ['ready', 'done']) add(one({}, { state, claims: [{ id: 'c1', npcId: 'npc-a', text: 'We paid.', turn: 1, caught: false }], facts: [{ id: 'f1', kind: 'evidence', text: 'The unpaid bill', turn: 2 }] }),
    [hand({ interest: 1 }), turn({}, [12, 3]), caught('c1', 'f1')], 'refused not_live', 'catch refused not_live');

  // Turns, and the last one taken back.
  const heard = (...ids) => ids.map((id, i) => ({ id, heroId: 'hero-a', what: i ? 'passed' : 'done', throw: `thr-${id}` }));
  add(one({}, { heard: heard('ev-1') }), [turn({ id: 'ev-1' }, [14, 2]), back], 'back frees a move');
  add(one({}, { heard: heard('ev-1', 'ev-0') }), [turn({ id: 'ev-1', stance: 'pressing' }, [3, 2]), back], 'back frees a move', 'another stays');
  add(one({}, { heard: [...heard('ev-7', 'ev-8'), { id: 'ev-9', heroId: 'hero-b', what: 'done', throw: 'thr-9' }] }), [turn({ id: 'ev-9', heroId: 'hero-b' }, [18, 2]), turn({ id: 'ev-7' }, [6, 2]), back], 'back frees a move', 'another stays');
  add(one({ doubt: 1 }), [turn({ approach: 'deceive', claim: 'The seal is real.' }, [19, 2]), back, back], 'refused nothing_before');
  add(one({ kind: 'survivor' }, { interest: 1 }), [turn({ approach: 'threaten' }, [2, 9]), back, turn({ approach: 'threaten', stance: 'guarded' }, [16, 9])]);
  add(one(), [turn({ help: true }, [4, 17]), turn({ help: true }, [4, 17]), back, turn({ help: true }, [12, 1])]);
  add(one(), [turn({ token: token('tok-1', 'favour', 'The well dug out', ['money']) }, [1, 1]), turn({ token: token('tok-1', 'favour', 'The well dug out', ['money']) }, [1, 1]), back, turn({ token: token('tok-1', 'favour', 'The well dug out', ['safety'], false) }, [10, 1])]);
  add(two({ t: 1 }, { f: 2 }), [turn({}, [15, 2]), hand({ speaker: 'npc-b' }), turn({ approach: 'evidence' }, [15, 2]), back]);
  // What the DM changed since is not a step, and stays.
  add(one({}, { showInterest: true }), [turn({}, [16, 2]), set({ showInterest: false }), back]);
  add(one(), [hand({ interest: 1 }), set({ title: 'The toll, once more', tokens: [{ id: 'tok-5', heroId: 'hero-a', kind: 'prep', text: 'A map of the drains', tags: [] }] }), back]);
  add(one(), [turn({ id: 'ev-4' }, [8, 2]), set({ heard: heard('ev-4', 'ev-3'), leans: { 'hero-a': { up: ['Charmed'], down: [], off: [], attitude: null } } }), back], 'back frees a move', 'another stays');
  add(one(), [set({ showInterest: true }), back], 'refused nothing_before');
  add(one(), [hand({ feel: { trust: 2 } }), set({ showInterest: true, title: 'By the water' }), back]);
  add(one({ kind: 'scholar' }, { tokens: [{ id: 'tok-6', heroId: 'hero-b', kind: 'prep', text: 'A borrowed robe', tags: [] }] }), [turn({ approach: 'evidence' }, [17, 2]), set({ tokens: [] }), back, turn({ approach: 'evidence' }, [2, 17])]);
  add(one({ f: 1 }), [turn({ approach: 'threaten' }, [18, 2]), back, set({ leans: { 'hero-b': { up: [], down: [], off: ['Frightened'], attitude: 'friendly' } } }), turn({ approach: 'bargain' }, [11, 2])]);

  // A lie shown up: by the talk itself, and refused for every reason.
  const claims = [{ id: 'c1', npcId: 'npc-a', text: 'We have never met the smugglers.', turn: 1, caught: false }, { id: 'c3', npcId: 'npc-a', text: 'The crates are ours.', turn: 3, caught: false }];
  const facts = [{ id: 'f2', kind: 'evidence', text: 'A letter in their hand', turn: 2 }, { id: 'f4', kind: 'secret', text: 'Whose crates they are', turn: 4 }];
  const lies = (who = {}, at = {}) => one(who, { claims: copy(claims), facts: copy(facts), turns: [1, 2, 3, 4].map((n) => oldLine(n)), ...at });
  add(lies(), [caught('c1', 'f2')], 'caught');
  add(lies({ doubt: 4 }), [caught('c1', 'f2')], 'caught', 'caught at 4');
  add(lies({ doubt: 4 }), [caught('c3', 'f4'), back], 'caught', 'caught at 4');
  add(lies({ gates: [['suspicion', 2]] }), [caught('c1', 'f4'), turn({}, [12, 2])], 'caught');
  add(lies({ gates: [['suspicion', 4]] }), [caught('c1', 'f2'), caught('c3', 'f4')], 'caught');
  add(lies({}, { interest: 5 }), [caught('c3', 'f4'), hand({ interest: -1 }), back], 'caught');
  add(lies(), [caught('c1', 'f2'), caught('c1', 'f4')], 'caught', 'catch refused caught');
  add(lies({ doubt: 1 }), [caught('c1', 'f2'), back, caught('c1', 'f2')], 'caught');
  add(lies({ doubt: 2 }), [caught('c3', 'f4'), caught('c3', 'f4')], 'caught', 'catch refused caught');
  for (const id of ['c9', 'c2']) add(lies(), [caught(id, 'f4')], 'catch refused no_claim');
  for (const id of ['f9', 'c1']) add(lies(), [caught('c1', id)], 'catch refused no_fact');
  add(lies(), [caught('c3', 'f2')], 'catch refused earlier_fact');
  add(lies({}, { facts: [{ id: 'f1', kind: 'evidence', text: 'The page torn out', turn: 1 }] }), [caught('c1', 'f1')], 'catch refused earlier_fact');
  add(one({ kind: 'ringleader' }, { marks: 'ssh' }), [turn({ approach: 'deceive', claim: 'Nobody sent us.' }, [20, 2]), turn({ token: token('tok-2', 'evidence', 'The letter that sent you', ['safety', 'money']) }, [1, 1]), caught('c1', 'tok-2'), back], 'caught');
  add(two({}, {}, { claims: [{ id: 'c1', npcId: 'npc-b', text: 'The bell was silent.', turn: 1, caught: false }], facts: [{ id: 'f2', kind: 'secret', text: 'Who rang the bell', turn: 2 }], turns: [oldLine(1), oldLine(2)] }), [caught('c1', 'f2'), hand({ speaker: 'npc-b' })], 'caught');

  // As long as an evening.
  add(one({}, { interest: 2, patience: 5 }), [...Array.from({ length: 66 }, (_, i) => (i % 5 === 4 ? turn({ approach: WAYS[i % 4], stance: MANNERS[i % 3] }, [1 + ((i * 7) % 20), 1 + ((i * 3) % 20)])
    : hand([{ patience: 1 }, { feel: { respect: i % 2 ? 1 : -1 } }, { interest: i % 3 ? -1 : 1 }, { patience: 1 }][i % 5]))), back]);
  return cases;
}

const STEPS = {
  hand: (s, x) => ask('byHand', () => social.byHand(s, copy(x.change), rules)),
  turn: (s, x) => ask('playTurn', () => social.playTurn(s, ...asAsked(x.move, x.dice), rules)),
  catch: (s, x) => ask('catchClaim', () => social.catchClaim(s, x.claimId, x.factId, rules)),
  back: (s) => ask('takeBack', () => social.takeBack(s)),
  set: (s, x) => ({ scene: { ...s, ...copy(x.fields) }, refused: null }),
};

function handRows() {
  rowsOf('hands.jsonl', 'H', handCases(), (c) => {
    let now = c.scene;
    let error = null;
    const steps = c.steps.map((x) => {
      if (error) return { ask: x, refused: null, after: null };
      try {
        const got = STEPS[x.do](copy(now), x);
        now = said(`${x.do}: the scene`, got.scene);
        return { ask: x, refused: said(`${x.do}: refused`, got.refused), after: now };
      } catch (err) {
        error = err.message;
        return { ask: x, refused: null, after: null };
      }
    });
    return { scene: c.scene, steps, ...(error ? { app_error: error } : {}) };
  });
}

/* ------------------------------------------------------------------ */
/* hand.jsonl                                                          */
/* ------------------------------------------------------------------ */

function deckCases() {
  const cases = [];
  let clock = 0;
  const at = () => { clock += 1; return `2026-12-0${1 + Math.floor(clock / 1000)}T18:${String(Math.floor(clock / 60) % 60).padStart(2, '0')}:${String(clock % 60).padStart(2, '0')}.000Z`; };
  const line = (type, payload, more = {}) => ({ id: `ev-d${clock + 1}`, ts: at(), type, characterId: 'hero-a', campaignId: 'camp-g5', payload, ...more });
  const secret = (what, more) => line('secret_learned', { what, from: 'a clerk', threadKey: `secret:${what}` }, more);
  const used = (what) => line('secret_used', { what, how: 'Said aloud', threadKey: `secret:${what}` });
  const kept = (to, what, more) => line('promise_kept', { to, ...(what === undefined ? {} : { what }), threadKey: `promise:${to}` }, more);
  const fight = (outcome) => line('encounter_end', { outcome, rounds: 4 }, { characterId: null });
  const page = (name, kind = 'handout') => ({ id: `pg-${clock + 1}`, kind, name, shown: true, campaignId: 'camp-g5', createdAt: at() });
  const mine = (n, kind, text) => ({ id: `own-${n}`, heroId: 'hero-a', kind, text });
  /** `played` picks by place out of the whole hand's ids: given, then events, then pages. */
  const add = (words, { events = [], pages = [], given: held = [], played = [], heroId = 'hero-a' }) => cases.push({ heroId, events, pages, given: held, played,
    asks: [...words, ...(played.length ? ['played'] : [])] });

  add(['secret'], { events: [secret('Who keeps the second key')] });
  add(['secret', 'only mine'], { events: [secret('The abbot cannot read', { for: 'me' }), secret('Where the boats go at night')] });
  add(['secret', 'only mine'], { events: [secret('The captain was paid', { for: 'dm' }), secret('My own name on the list', { for: 'me' })] });
  add(['secret', 'only mine', 'used'], { events: [secret('The well is dry', { for: 'me' }), secret('The mayor sleeps at the mill'), used('The mayor sleeps at the mill')] });
  add(['used'], { events: [secret('The gate opens inward'), used('The gate opens inward')] });
  add(['secret', 'used'], { events: [secret('Two wills were signed'), used('Two wills were signed'), secret('The third is forged')] });
  add(['secret', 'used'], { events: [secret('The bell is cracked'), secret('The ringer is deaf'), used('The bell is cracked')] });
  add(['used'], { events: [used('The salt was sand'), secret('The salt was sand')] });
  add(['secret'], { events: [secret('   '), secret('A door behind the oven'), secret('Hers alone', { characterId: 'hero-b' })] });
  add(['evidence'], { pages: [page('The ferry bill'), page('The Lower Town', 'place')] });
  add(['evidence'], { pages: [page('A torn map'), page('  '), page('The surgeon\'s note')] });
  add(['evidence', 'secret'], { events: [secret('The clerk drinks')], pages: [page('Pay list')] });
  add(['evidence'], { pages: [page('Letter in green ink'), page('Letter in black ink'), page('The seal')], heroId: 'hero-b' });
  add(['favour'], { events: [kept('Old Wen', 'mend the roof')] });
  add(['favour'], { events: [kept('Old Wen'), kept('  ', 'nothing at all'), kept('The miller', 'carry the flour')] });
  add(['favour', 'force'], { events: [kept('Sister Aude', 'sit with the sick'), fight('won')] });
  add(['favour'], { events: [kept('The ferryman', 'find the oar'), kept('The ferryman', 'hers to keep', { characterId: 'hero-b' })] });
  add(['favour'], { events: [line('promise_made', { to: 'The widow', what: 'bring him home' }), kept('The widow', 'bring word')] });
  add(['force'], { events: [fight('lost'), fight('won')] });
  add(['force'], { events: [fight('won'), secret('Used up', { characterId: 'hero-b' })] });
  add(['lost'], { events: [fight('won'), fight('lost')] });
  add(['lost', 'secret'], { events: [secret('They run at the horn'), fight('lost')] });
  add(['lost'], { events: [fight('lost')], pages: [page('Kitchen rules', 'lore')] });
  add(['lost', 'prep'], { events: [fight('fled')], given: [mine(1, 'prep', 'A rope under the window')] });
  add(['prep'], { given: [mine(2, 'prep', 'The cook owes us'), mine(3, 'prep', 'A spare key')] });
  add(['prep', 'evidence'], { given: [mine(4, 'evidence', 'The stolen ledger'), mine(5, 'prep', 'A boat waiting')] });
  // Everything there is, and some of it played.
  const whole = () => ({ events: [secret('The vault has a drain'), kept('The mason', 'pay his wage'), secret('The mason talks', { for: 'me' }), fight('won')], pages: [page('Plan of the vault'), page('The mason\'s bill')],
    given: [mine(6, 'prep', 'A cart with a false floor'), mine(7, 'secret', 'What the DM handed out')] });
  const all_ = ['secret', 'evidence', 'favour', 'force', 'prep', 'only mine'];
  add(all_, whole());
  for (const pick of [(d) => [d.events[0].id], (d) => [d.given[0].id, d.pages[1].id], (d) => [d.events[3].id, d.events[1].id, 'ev-nobody'], (d) => [...d.events, ...d.pages, ...d.given].map((x) => x.id)]) {
    const d = whole();
    const played = pick(d);
    add(played.length > 5 ? ['all of it'] : played.length === 1 ? all_ : played.length === 2 ? ['secret', 'evidence', 'favour', 'force', 'only mine'] : ['secret', 'evidence', 'prep', 'only mine'], { ...d, played });
  }
  const again = whole();
  add(['secret', 'evidence', 'prep'], { ...again, heroId: 'hero-a', events: again.events.slice(0, 1), played: [again.events[0].id, again.pages[0].id].slice(1) });
  add([], {});
  return cases;
}

function deckRows() {
  rowsOf('hand.jsonl', 'D', deckCases(), ({ asks: _, ...c }) => ({ ...c, ...answered(nothing('tokens'), () => ({
    tokens: ask('handOf', () => handOf(copy(c))).map((x) => ({ id: said('handOf(): id', x.id), kind: said('handOf(): kind', x.kind), text: said('handOf(): text', x.text), onlyMine: said('handOf(): onlyMine', x.onlyMine) })),
  })) }));
}

/* ------------------------------------------------------------------ */
/* tokens.jsonl                                                        */
/* ------------------------------------------------------------------ */

function tokenCases() {
  const cases = [];
  const own = { evidence: 'truth', favour: 'honour', secret: 'secrecy', force: 'safety', prep: '' };
  /** `tags`: what its words are written to give, beside the kind's own. `open`: the tags of what stands, one after the other. */
  const add = (kind, text, tags, open, want, { interest = 2, held = true } = {}) => {
    const objections = open.map((o, i) => ({ id: `o${i + 1}`, text: SAYINGS[i].text, tags: o.split(' ').filter(Boolean), shown: true, answered: false }));
    if (held) objections.push({ id: `o${open.length + 1}`, text: 'And who would believe it?', tags: ['truth', 'money'], shown: false, answered: false });
    cases.push({ kind, text, scene: scene(`scn-k${cases.length + 1}`, { people: { 'npc-a': person({ kind: KINDS[cases.length % 6], moves: 'bargain', stops: 'threaten' }) }, interest, objections, marks: '' }),
      asks: [kind, want === 'none' ? 'fits none' : 'fits', ...(want === 'second' ? ['fits the second'] : []), ...new Set([own[kind], ...tags.split(' ')].filter(Boolean).map((t) => `tag ${t}`))] });
  };
  const WORDS = [
    ['A bag of coins and a debt', 'money honour'], ['The guard was hurt', 'safety'], ['Warrants from the judge', 'law'], ['An oath, and the shame of it', 'honour'],
    ['His daughters and his wife', 'family'], ['The relic of the temple', 'faith'], ['The guild wants the crown', 'power'], ['A witness with a map', 'truth'],
    ['Orders to hold this post', 'duty'], ['Whispers behind a mask', 'secrecy'], ['A blue ribbon', ''], ['12 of 13!', ''],
    ['The thief took the gold', 'law money'], ['Danger in the old temples', 'safety faith'], ['Their brother is a priest', 'family faith'],
  ];
  // Each of the five, with words that fit what stands, the second thing that stands, or nothing.
  TOKENS.forEach((kind, k) => {
    WORDS.forEach(([text, tags], i) => {
      const mine = [own[kind], ...tags.split(' ')].filter(Boolean);
      const off = Object.keys(rules.tags).filter((t) => !mine.includes(t));
      const miss = off[(i + k) % off.length];
      const hit = mine[(i + k) % Math.max(1, mine.length)];
      const way = !hit || (i + 2 * k) % 5 === 0 ? 'none' : (i + k) % 5 === 1 ? 'second' : 'first';
      add(kind, `${text}${'.'.repeat(k)}`, tags, way === 'none' ? [miss, off[(i + k + 3) % off.length]].slice(0, 1 + (i % 2)) : way === 'second' ? [miss, `${hit} ${off[(i + 5) % off.length]}`] : [`${hit} ${miss}`, ...(i % 3 ? [] : [hit])],
        way, { interest: i % 5, held: i % 4 !== 3 });
    });
  });
  // How a word is found: as it is, or with one s; never inside another, whatever its letters look like.
  add('prep', 'THE LEDGER, STOLEN', 'truth', ['truth'], 'first');
  add('prep', 'Golden coinage and lawless guards', 'safety', ['money law'], 'none');
  add('prep', 'judge\'s seal; the thief\'s mother', 'law family', ['faith', 'family'], 'second');
  add('prep', 'Nobody saw', 'truth secrecy', ['secrecy'], 'first');
  add('evidence', 'The stolen ledger, with the judge\'s seal', 'law', ['duty', 'law'], 'second');
  add('secret', 'The harbour master owes the guild three debts', 'money honour power', ['honour duty'], 'first');
  add('favour', 'Watched the children for a night', '', ['family'], 'none');
  add('force', 'Five wolves', '', ['faith', 'safety'], 'second');
  for (const [i, text] of ['A song of the sea', 'Three blue stones', 'An old coat', 'The way through the marsh', 'A key to no door', 'Salt', 'A name on a wall'].entries()) add('prep', text, '', [['money', 'law', 'family'][i % 3], 'power duty'].slice(0, 1 + (i % 2)), 'none', { interest: i % 5 });
  return cases;
}

function tokenRows() {
  rowsOf('tokens.jsonl', 'K', tokenCases(), (c) => ({ kind: c.kind, text: c.text, scene: c.scene, ...answered(nothing('tags', 'result', 'objection', 'fact'), () => {
    const tags = copy(ask('tagsOf', () => social.tagsOf(c.kind, c.text, rules)));
    const played = token('tok-k', c.kind, c.text, BREAK === 'token' ? [] : tags, null);
    const got = ask('playTurn', () => social.playTurn(copy(c.scene), move({ token: played }), { dice: [1, 1], skill: 0, total: null, added: 0 }, rules));
    const after = given('playTurn().scene', got.scene);
    const hit = c.scene.objections.find((o) => after.objections.some((x) => x.id === o.id && x.answered && !o.answered));
    return { tags, result: said('playTurn().result', got.result), objection: hit?.id ?? null, fact: BREAK === 'token' ? null : said('the fact', after.facts[c.scene.facts.length] ?? null) };
  }) }));
}

/* ------------------------------------------------------------------ */
/* replies.jsonl                                                       */
/* ------------------------------------------------------------------ */

const STRONGEST = ['fear+', 'fear-', 'suspicion+', 'trust+', 'trust-', 'respect+', 'respect-', 'affection+', 'affection-', 'none'];

function replyCases() {
  const cases = [];
  const add = (kind_, who, at, ...asks) => {
    const id = `scn-r${cases.length + 1}`;
    cases.push({ case: kind_, scene: scene(id, { people: { 'npc-a': person(who) }, ...at }), npcId: 'npc-a', seed: `${id}:1:npc-a`, asks: [kind_, ...asks] });
  };
  for (const kind of KINDS) {
    for (let interest = 0; interest <= 5; interest += 1) for (let patience = 0; patience <= 5; patience += 1) for (const marks of ['sh', 'ah']) add('walk', { kind }, { interest, patience, marks });
  }
  // States with a feeling that shows. The others are small, or as great and later in the order.
  const letter = { fear: 'f', suspicion: 'doubt', trust: 't', respect: 'r', affection: 'a' };
  const order = Object.keys(letter);
  const clocks = round([[2, 3], [0, 1], [3, 2], [4, 4], [1, 5], [5, 3], [2, 0], [3, 1], [1, 2], [4, 1], [2, 5]]);
  const marks = round(['sh', 'ah', 'ssh', 'h', 's', 'aa', 'as']);
  const last = round([null, 'object', null, 'warn', 'stall', 'test', null, 'leave']);
  for (const kind of KINDS) {
    for (const [i, word] of [...STRONGEST, ...STRONGEST].entries()) {
      const [axis, sign] = [word.slice(0, -1), word.at(-1) === '-' ? -1 : 1];
      const size = 2 + ((i + KINDS.indexOf(kind)) % 4);
      const who = { kind, t: i % 3 === 0 ? 1 : 0, r: i % 4 === 1 ? -1 : 0, a: i % 5 === 2 ? 1 : 0, f: i % 7 === 3 ? -1 : 0, doubt: i % 6 === 0 ? 1 : 0, reply: last() };
      if (word !== 'none') {
        who[letter[axis]] = sign * size;
        const later = order[order.indexOf(axis) + 1];
        if (i >= STRONGEST.length && later && later !== 'suspicion') who[letter[later]] = -sign * size;
      }
      const [interest, patience] = clocks();
      add('state', who, { interest, patience, marks: marks() }, kind, word);
    }
  }
  // Two or more answers with the same score at the top.
  for (const [kind, at] of [['keeper', 'h'], ['scholar', 'h'], ['ringleader', 'h'], ['survivor', 'h'], ['oathkeeper', 'sh']]) {
    for (const [i, interest] of [2, 3, 2, 3, 2, 3].entries()) {
      // From 3 on, with nothing in the way, giving ground is there as well, and is not as good.
      add('state', { kind }, { interest, patience: 2 + (i % 4), marks: at, title: `The same again, ${i}` }, kind, 'none', 'a tie');
    }
  }
  // What they said last would be said again, but for having just been said.
  for (const kind of ['keeper', 'scholar', 'ringleader', 'survivor']) {
    for (const [interest, patience, trust] of [[2, 3, 1], [3, 2, 1], [2, 1, 1], [3, 4, 1], [2, 2, 1]]) add('state', { kind, t: trust, reply: 'ask' }, { interest, patience, marks: 'h' }, kind, 'none', 'kept from the top');
  }
  return cases;
}

function replyRows() {
  rowsOf('replies.jsonl', 'A', replyCases(), (c) => ({ case: c.case, scene: c.scene, npcId: c.npcId, seed: c.seed, ...answered(nothing('ranked', 'strongest', 'cue'), () => {
    const ranked = ask('rankReplies', () => social.rankReplies(copy(c.scene), c.npcId, c.seed, rules)).map((x) => ({ move: said('rankReplies(): move', x.move), score: said('rankReplies(): score', x.score) }));
    if (BREAK === 'reply') ranked.reverse();
    return { ranked, strongest: said('strongest()', ask('strongest', () => social.strongest(copy(c.scene.people[c.npcId])))),
      cue: said('cueFor()', ask('cueFor', () => social.cueFor(copy(c.scene), c.npcId, given('the best answer', ranked[0]?.move), c.seed, rules))) };
  }) }), 4);
}

/* ------------------------------------------------------------------ */
/* band.jsonl and play.jsonl                                           */
/* ------------------------------------------------------------------ */

const PARTIES = [['strong', 1, 5, 3], ['strong', 5, 7, 4], ['none', 1, 2, 3], ['none', 5, 3, 4]];
const SCENES = 10000;
const KEPT = 10;

function bandRows() {
  const cases = PARTIES.flatMap(([party, level, askWith, probe]) => [['plain', false], ['plain', true], ['probe', false], ['random', false], ['press', false]].map(([policy, withToken]) => ({
    party, level, policy, token: withToken, ask: askWith, probe, seed: `g5-${party}-${level}-${policy}${withToken ? '-token' : ''}`, n: SCENES, asks: [policy, ...(withToken ? ['token'] : [])] })));
  const higher = BREAK === 'band' ? 4 : 0;
  const play = (c, i, keep = false) => ask('playScene', () => playScene({ party: { ask: c.ask + higher, probe: c.probe + higher }, policy: c.policy, token: c.token, seed: `${c.seed}:${i}`, keep, rules }));
  rowsOf('band.jsonl', 'B', cases, ({ asks: _, ...c }) => ({ ...c, ...answered(nothing('ends', 'rolls'), () => {
    let ends = '';
    let rolls = 0;
    for (let i = 0; i < c.n; i += 1) {
      const got = play(c, i);
      ends += given('playScene().end', got.end);
      rolls += given('playScene().rolls', got.rolls);
    }
    return { ends, rolls };
  }) }));
  const few = cases.flatMap((c, b) => Array.from({ length: KEPT }, (_, index) => ({ c, band: num('B', b), index, asks: [] })));
  rowsOf('play.jsonl', 'P', few, ({ c, band, index }) => ({ band, index, ...answered(nothing('start', 'turns', 'end'), () => {
    const got = play(c, index, true);
    return { start: said('playScene().start', got.start), turns: given('playScene().turns', got.turns).map((t) => ({ move: said('a turn: move', t.move), dice: said('a turn: dice', t.dice), out: outOf(given('a turn: out', t.out)), after: said('a turn: after', t.after) })),
      end: said('playScene().end', got.end) };
  }) }));
}

/* ------------------------------------------------------------------ */
/* opens.jsonl                                                         */
/* ------------------------------------------------------------------ */

/** A record of `npcs`, as the World book keeps it. */
const record = (id, name, more = {}) => ({ id, name, campaignId: 'camp-g5', shown: true, disposition: 0, where: 'The lower town', want: 'Peace and quiet', updatedAt: '2026-11-30T12:00:00.000Z', ...more });
const entry = (id, approach, found) => ({ id, text: MOVES_THEM[approach], approach, ...(found === undefined ? {} : { found }) });

function openCases() {
  const cases = [];
  const add = (persons, at, ...asks) => {
    const id = `scn-o${cases.length + 1}`;
    const cast = at.cast || Object.keys(persons);
    const { cast: _, marks = '', ...more } = at;
    const s = scene(id, { people: {}, state: 'ready', speaker: cast[0], marks, ...more });
    delete s.liveAt;
    cases.push({ scene: { ...s, cast }, persons, asks });
  };
  const A = 'npc-tamsin';
  const B = 'npc-hale';
  for (const [i, kind] of KINDS.entries()) {
    for (const [disposition, social_] of [[0, {}], [3 - 2 * i, { int: 9 + 2 * i, respect: 1, fear: -1, affection: i - 2 }], [-4 + i, { suspicion: i % 4, affection: 2 }]]) {
      add({ [A]: record(A, 'Tamsin Reed', { disposition, social: { archetype: kind, ...social_ } }) }, i % 2 ? {} : { marks: 'hh', from: i }, kind, 'a sheet');
    }
  }
  add({ [A]: record(A, 'Tamsin Reed') }, {}, 'no sheet');
  add({ [A]: (({ disposition, ...r }) => r)(record(A, 'Tamsin Reed')) }, { marks: 'sh' }, 'no sheet');
  add({ [A]: record(A, 'Tamsin Reed', { social: { archetype: 'poet', int: 17 } }) }, {}, 'a sheet', 'an archetype nobody knows');
  add({ [A]: record(A, 'Tamsin Reed', { disposition: 5, social: { archetype: 'keeper', affection: -5 } }) }, {}, 'a sheet');
  add({ [A]: record(A, 'Tamsin Reed', { disposition: -8, social: { archetype: 'survivor', affection: 2 } }) }, {}, 'a sheet');
  add({ [A]: record(A, 'Tamsin Reed', { disposition: 9 }) }, { marks: 'hsh' }, 'no sheet');
  // What puts them off cannot be what moves them.
  const both = (kind, moves, stops) => ({ [A]: record(A, 'Tamsin Reed', { social: { archetype: kind, motivations: moves.map((w, i) => entry(`mv-${i}`, w)), pitfalls: stops.map((w, i) => entry(`pt-${i}`, w)) } }) });
  add(both('keeper', ['appeal'], ['appeal']), {}, 'a sheet', 'a pitfall left out', 'and none left');
  add(both('scholar', ['threaten', 'evidence'], ['evidence', 'threaten']), {}, 'a sheet', 'a pitfall left out', 'and none left');
  add(both('oathkeeper', ['bargain'], []), {}, 'a sheet', 'a pitfall left out', 'and none left');
  add(both('official', ['bargain', 'deceive'], ['deceive', 'appeal']), {}, 'a sheet', 'a pitfall left out');
  add(both('survivor', ['appeal'], ['evidence', 'appeal', 'threaten']), {}, 'a sheet', 'a pitfall left out');
  add(both('ringleader', [], ['evidence', 'bargain']), {}, 'a sheet', 'a pitfall left out');
  // What was found out before.
  for (const [kind, found] of [['keeper', [true, false]], ['scholar', [true, true]], ['official', [false, true]]]) {
    add({ [A]: record(A, 'Tamsin Reed', { disposition: 1, social: { archetype: kind, motivations: [entry('m-a', 'appeal', found[0])], pitfalls: [entry('p-a', 'deceive', found[1])],
      gates: [{ id: 'g-1', axis: 'fear', at: 4, text: 'gives up the guild' }] } }) }, { marks: 'sh' }, 'a sheet', 'found before');
  }
  // Somebody of the cast is gone, or all of them.
  const hale = { [B]: record(B, 'Brother Hale', { disposition: -3, social: { archetype: 'oathkeeper', int: 16 } }) };
  add(hale, { cast: [A, B] }, 'one is missing', 'a sheet');
  add(hale, { cast: [B, A], marks: 'hs' }, 'one is missing', 'a sheet');
  add(hale, { cast: [A, 'npc-ode', B] }, 'one is missing', 'a sheet');
  add({ ...hale, [A]: record(A, 'Tamsin Reed') }, { cast: [A, B, 'npc-ode'], speaker: B }, 'one is missing', 'a sheet');
  add({ ...hale, [A]: record(A, 'Tamsin Reed') }, { cast: [A, B], speaker: B }, 'a sheet');
  for (const cast of [[A], [A, B], [A, B, 'npc-ode']]) add({}, { cast }, 'nobody');
  for (const state of ['live', 'done']) add({ [A]: record(A, 'Tamsin Reed') }, { state }, 'not ready');
  for (const [marks, clocks] of [['', {}], ['sh', { interest: 2, patience: 3 }], ['hh', { flat: true }]]) add({ [A]: record(A, 'Tamsin Reed', { disposition: 3 }) }, { simple: true, marks, ...clocks }, 'simple', 'no sheet');
  return cases;
}

function openRows() {
  rowsOf('opens.jsonl', 'O', openCases(), (c) => ({ scene: c.scene, persons: c.persons, ...answered(nothing('refused', 'after'), () => {
    const got = ask('openScene', () => social.openScene(copy(c.scene), copy(c.persons), rules));
    return { refused: said('openScene().refused', got.refused), after: said('openScene().scene', got.scene) };
  }) }));
}

/* ------------------------------------------------------------------ */
/* ends.jsonl                                                          */
/* ------------------------------------------------------------------ */

function endCases() {
  const cases = [];
  const A = 'npc-tamsin';
  const B = 'npc-hale';
  const TALK = '2026-12-01T19:00:00.000Z';
  const LATER = '2026-12-02T20:00:00.000Z';
  const whoNext = round(['Tamsin Reed', 'somebody', 'the keeper of the Bent Oar']);
  /**
   * `now` is how the speaker stands in the scene, with `start` what they came in with; `was` is
   * their record. `later`: `{ by, now }` of a second talk with them, or none.
   */
  const add = ({ now = {}, was = {}, sheet = null, interest = 2, deal = null, faction = null, at = {}, other = null, gone = false, later = null, how = null }, ...words) => {
    const id = `scn-e${cases.length + 1}`;
    const people = { [A]: person({ moves: 'appeal', stops: 'bargain', ...now }), ...(other ? { [B]: person({ name: 'Brother Hale', kind: 'oathkeeper', ...other }) } : {}) };
    const s = scene(id, { people, speaker: A, interest, patience: 1, liveAt: TALK, ...at });
    const persons = { ...(gone ? {} : { [A]: record(A, 'Tamsin Reed', { disposition: people[A].start, ...was, ...(sheet ? { social: sheet } : {}) }) }),
      ...(other && !other.gone ? { [B]: record(B, 'Brother Hale', { disposition: people[B].start }) } : {}) };
    const step = deal ?? (s.simple ? (interest >= 4 ? 4 : 1) : interest);
    const by = (p, speaks) => { const d = Math.min(5, Math.max(-5, p.trust + p.affection)) - p.start; return d >= 2 ? 1 : d <= -2 ? -1 : speaks && step === 0 ? -1 : speaks && step === 5 ? 1 : 0; };
    const found = [...people[A].motivations, ...people[A].pitfalls].some((x) => x.found);
    const regard = persons[A]?.disposition;
    cases.push({ scene: s, how: how || (interest >= 4 ? 'over' : 'stopped'), deal, faction, who: whoNext(), persons,
      later: later && { scene: { ...scene(`${id}b`, { people: { [A]: person({ moves: 'appeal', stops: 'bargain', ...later.now }) }, speaker: A, state: 'done', liveAt: LATER }), end: { how: 'over', deal: 3, id: 'price' } }, by: later.by },
      asks: [`deal ${step}`, ...words, ...(deal !== null && deal !== interest ? ['deal is not the Interest'] : []), ...(faction ? ['a faction'] : []), ...(later ? ['later'] : []),
        ...new Set([...(by(people[A], true) && !gone ? [`by ${by(people[A], true)}`] : []), ...(other && !other.gone && by(people[B], false) ? [`by ${by(people[B], false)}`] : [])]),
        ...(gone || other?.gone ? ['one is missing'] : []), ...(regard >= 5 || regard <= -5 ? ['regard at its end'] : []), ...(!sheet && !gone ? ['no sheet', ...(found ? ['no sheet, found out'] : [])] : [])] });
  };
  const sheet = (more = {}) => ({ archetype: 'keeper', int: 12, respect: 0, fear: 0, affection: 0, trust: 0, suspicion: 0, motivations: [entry('m1', 'appeal', false)], pitfalls: [entry('p1', 'bargain', false)], gates: [], ...more });

  // Every Interest as its own end, treated well, badly and neither.
  const feelNext = round([{ start: 0, t: 1, a: 1, r: 2 }, { start: 0, t: -1, a: -1, f: 2 }, { start: 1, t: 1, r: 1 }, { start: 2, t: 0, a: 0, doubt: 2 }, { start: -2, t: 0, a: 1 }]);
  const byNext = round([0, 1, -1]);
  const factions = round([null, 'fac-watch', null, 'fac-ferry']);
  for (let interest = 0; interest <= 5; interest += 1) {
    for (const [i, later] of [true, false, false].entries()) {
      add({ now: feelNext(), sheet: sheet(i === 1 ? { motivations: [entry('m1', 'appeal', true)] } : {}), interest, faction: factions(), later: later ? { by: byNext(), now: feelNext() } : null });
    }
  }
  // Another deal than the Interest says.
  for (const [interest, deal] of [[4, 3], [2, 0], [5, 1], [0, 5], [3, 4], [1, 2], [2, 5], [4, 0]]) add({ now: feelNext(), sheet: sheet(), interest, deal, faction: 'fac-watch' });
  // One roll: a yes or a no, and nothing between, unless the DM says so.
  for (const interest of [3, 4, 3, 4, 3, 4, 4]) add({ now: { ...feelNext(), moves: '', stops: '' }, interest, at: { simple: true, marks: '', patience: 0 }, faction: factions() }, interest >= 4 ? 'simple, won' : 'simple, lost');
  add({ now: feelNext(), interest: 3, deal: 3, at: { simple: true, marks: '', patience: 0 } });
  // Regard at its end, and beyond it.
  for (const [disposition, now, interest] of [[5, { start: 5, t: 5 }, 5], [8, { start: 5, t: 5 }, 5], [-5, { start: -5, t: -5 }, 0], [-9, { start: -5, t: -5 }, 0], [7, { start: 5, t: 1, a: 1 }, 2], [-7, { start: -5, t: -1, a: 0 }, 3], [4, { start: 4, t: 5 }, 5]]) {
    add({ now, was: { disposition }, sheet: sheet(), interest, later: disposition === 8 || disposition === -9 ? { by: disposition > 0 ? 1 : -1, now: { t: 1 } } : null });
  }
  // More than one in the talk; somebody who is gone.
  add({ now: { start: 0, t: 2 }, other: { start: 0, t: -2 }, interest: 3 });
  add({ now: { start: 0 }, other: { start: -1, t: 1, moves: 'appeal+' }, interest: 5 });
  add({ now: { start: 0, moves: 'appeal+' }, other: { start: 0, t: -1, a: -1, gone: true }, interest: 0 });
  add({ now: { start: 1, t: 1 }, other: { start: 0, t: 2 }, gone: true, interest: 4 });
  add({ now: { start: 1, t: -1 }, other: { start: 0, a: -2 }, gone: true, interest: 2 });
  add({ now: { start: 0, t: 1, a: 2 }, other: { start: 3, t: 0, gone: true }, interest: 3, sheet: sheet(), later: { by: 0, now: { f: 1 } } });
  // What was found out about somebody nobody wrote a sheet for, and about somebody with one.
  for (const [moves, stops, later] of [['appeal+', 'bargain', true], ['appeal', 'bargain+', false], ['appeal+', 'bargain+', true], ['bargain+ evidence', '', false], ['appeal', 'threaten+', true], ['appeal', 'bargain', true]]) {
    add({ now: { ...feelNext(), moves, stops }, later: later ? { by: byNext(), now: { moves: 'appeal evidence+', stops: 'bargain' } } : null });
  }
  for (const [mine, stops] of [[['appeal', true], ['bargain', false]], [['appeal', false], ['bargain', true]]]) {
    add({ now: { ...feelNext(), moves: 'appeal+', stops: 'bargain' }, sheet: sheet({ motivations: [entry('m1', ...mine), entry('m7', 'deceive', false)], pitfalls: [entry('p1', ...stops)] }), later: { by: 1, now: { stops: 'bargain+' } } });
  }
  // A pitfall that was left out when the talk opened is still theirs.
  for (const interest of [1, 3, 4]) add({ now: { ...feelNext(), moves: 'appeal+', stops: '' }, sheet: sheet({ pitfalls: [entry('p1', 'appeal', interest === 3), ...(interest === 4 ? [entry('p2', 'threaten', false)] : [])] }), interest }, 'a pitfall was left out');
  // Written already, with another after it; and twenty that were written since.
  const talks = (...ids) => ids.map((x, i) => ({ id: x, at: `2026-12-${String(i + 1).padStart(2, '0')}T19:00:00.000Z` }));
  for (const interest of [0, 2, 5, 4]) {
    const id = `scn-e${cases.length + 1}`;
    add({ now: { start: 0, t: 2 }, sheet: sheet({ fear: 2, talks: talks('scn-old', id, 'scn-since') }), interest }, 'written already');
  }
  add({ now: { start: 0, t: 2, f: 3 }, sheet: sheet({ talks: talks(...Array.from({ length: 20 }, (_, i) => `scn-was${i}`)).map((x) => ({ ...x, at: `2026-11-${x.at.slice(8)}` })) }), interest: 4, later: { by: 0, now: { f: 1 } } });
  add({ now: { start: 1, t: 3, f: 3 }, sheet: sheet({ fear: 1, suspicion: 1, talks: [{ id: 'scn-next', at: '2026-12-01T21:00:00.000Z' }] }), interest: 3 }, 'late');
  add({ now: { start: 0, a: -2, doubt: 3, moves: 'appeal+' }, sheet: sheet({ trust: 2, talks: [{ id: 'scn-next', at: LATER }, { id: 'scn-before', at: '2026-11-01T21:00:00.000Z' }] }), interest: 1, how: 'over' }, 'late');
  return cases;
}

function endRows() {
  const settle = (r, s, by) => ask('settlePerson', () => social.settlePerson(copy(r), copy(s), by));
  const forget = (r) => { const out = copy(r); if (out.social) delete out.social.talks; return out; };
  rowsOf('ends.jsonl', 'E', endCases(), (c) => {
    const row = { scene: c.scene, how: c.how, deal: c.deal, faction: c.faction, who: c.who, persons: c.persons };
    return { ...row, ...answered(nothing('out', 'after', 'twice', 'later', 'again', 'open'), () => {
      const own = c.deal ?? (c.scene.simple ? (c.scene.interest >= 4 ? 4 : 1) : c.scene.interest);
      const end = { how: c.how, deal: BREAK === 'end' ? 5 - own : c.deal, faction: c.faction, who: c.who, persons: copy(c.persons) };
      const got = ask('endOf', () => social.endOf(copy(c.scene), end, rules));
      const out = { refused: said('endOf().refused', got.refused), scene: said('endOf().scene', got.scene), by: said('endOf().by', got.by), faction: said('endOf().faction', got.faction), rumour: said('endOf().rumour', got.rumour) };
      const each = (records) => Object.fromEntries(Object.entries(records).map(([id, r]) => [id, copy(settle(r, out.scene, out.by[id]))]));
      let after = each(c.persons);
      if (BREAK === 'end') after = each(Object.fromEntries(Object.entries(after).map(([id, r]) => [id, forget(r)])));
      const twice = each(after);
      const s = c.scene.speaker;
      let later = null;
      if (c.later && c.persons[s]) {
        const first = copy(settle(after[s], c.later.scene, c.later.by));
        later = { ...c.later, after: first, again: copy(settle(first, out.scene, out.by[s])), late: copy(settle(settle(c.persons[s], c.later.scene, c.later.by), out.scene, out.by[s])) };
      }
      const again = ask('endOf', () => social.endOf(copy(out.scene), end, rules));
      const open = ask('openThreads', () => openThreads([{ id: 'ev-rumour', ts: '2026-12-01T21:00:00.000Z', type: 'rumour_heard', payload: { what: out.rumour, threadKey: `rumour:${c.scene.id}` } }]));
      return { out, after, twice, later, again: { refused: said('endOf().refused', again.refused), scene: said('endOf().scene', again.scene), by: again.by ?? null, faction: again.faction ?? null, rumour: again.rumour ?? null },
        open: open.map((t) => ({ kind: said('a thread: kind', t.kind), key: said('a thread: key', t.key) })) };
    }) };
  });
}

/* ------------------------------------------------------------------ */
/* routes.jsonl                                                        */
/* ------------------------------------------------------------------ */

const READERS = ['ann', 'bo', 'everybody', 'unseated', 'dm'];
const HERO = { ann: 'hero-a', bo: 'hero-b' };
const CASES = ['live', 'ready', 'removed', 'elsewhere', 'done', 'put_back', 'moved', 'damaged', 'gone', 'person'];
/** An id of the same form that is nobody's. */
const NOBODYS = { scenes: 'scn-zzzzzzzzzz', npcs: 'npc-zzzzzzzzzz', campaigns: 'camp-zzzzzzzzzz' };
const TABLES = 'camp-a';
const OTHERS_ = 'camp-b';

/** A person as the DM saved them. `tag` is in every word that is the DM's own, so none can be met by chance. */
function someone(id, name, tag, archetype, more = {}) {
  return { id, name, campaignId: TABLES, disposition: 1, where: 'By the water', want: 'To be left in peace', firstMet: 3, notes: `Notes ${tag}: owes the ${tag} brotherhood.`, ...more,
    social: { archetype, int: 14, respect: 1, fear: 2, affection: 1, trust: 0, suspicion: 2, motivations: [{ id: 'sm-1', text: `Sheet ${tag}: a quiet harbour`, approach: 'appeal', found: false }],
      pitfalls: [{ id: 'sp-1', text: `Sheet ${tag}: loud boots`, approach: 'threaten', found: false }], gates: [{ id: 'sg-1', axis: 'fear', at: 4, text: `Sheet ${tag}: opens the cellar` }], talks: [] } };
}

/**
 * A scene as the DM saved it, with every sort of thing in it that a phone is not told: an objection held
 * back before one that is said, what nobody found out, gates, claims, facts, and what each hero played.
 */
function talk(id, tag, cast, more = {}) {
  const inIt = (npc, i) => ({ name: npc.name, archetype: npc.social.archetype, int: 14, trust: 1, respect: 1, fear: 2, affection: 0, suspicion: 2, start: 1,
    motivations: [{ id: 'm1', text: `Kept ${tag} ${i}: the ferry back`, approach: 'appeal', found: false }, { id: 'm2', text: `Known ${tag} ${i}: a fair price`, approach: 'bargain', found: i === 0 }],
    pitfalls: [{ id: 'p1', text: `Known ${tag} ${i}: being hurried`, approach: 'threaten', found: i === 0 }, { id: 'p2', text: `Kept ${tag} ${i}: old names`, approach: 'evidence', found: false }],
    gates: [{ id: 'g1', axis: 'fear', at: 3, text: `Gate ${tag} ${i}: names the buyer`, open: false }], reply: 'ask' });
  const played = [
    { n: 1, heroId: 'hero-a', approach: 'appeal', stance: 'sincere', find: null, token: { id: `tok-${tag}-a`, kind: 'evidence', text: `Shown ${tag} by ann` }, claim: null, result: 'token', dc: null, total: null, moveId: `ev-${tag}-1`, replies: {} },
    { n: 2, heroId: 'hero-b', approach: 'deceive', stance: 'guarded', find: null, token: null, claim: `Claimed ${tag} by bo`, result: 'won', dc: 17, total: 19, moveId: `ev-${tag}-2`, replies: {} },
    { n: 3, heroId: 'hero-b', approach: 'appeal', stance: 'sincere', find: null, token: { id: `tok-${tag}-b`, kind: 'secret', text: `Shown ${tag} by bo` }, claim: null, result: 'token', dc: null, total: null, moveId: null, replies: {} },
    { n: 4, heroId: 'hero-a', approach: 'deceive', stance: 'pressing', find: null, token: null, claim: `Claimed ${tag} by ann`, result: 'won5', dc: 17, total: 23, moveId: `ev-${tag}-4`, replies: {} },
  ];
  return { id, title: `The matter of the ${tag} bell`, campaignId: TABLES, state: 'ready', cast: cast.map((p) => p.id), speaker: cast[0].id, interest: 3, patience: 2, flat: false, simple: false, showInterest: false, helped: true,
    after: `After ${tag}: the key to the tower`, people: Object.fromEntries(cast.map((p, i) => [p.id, inIt(p, i)])),
    objections: [{ id: 'o1', text: `Unsaid ${tag} first`, tags: ['money'], shown: false, answered: false }, { id: 'o2', text: `Said ${tag} aloud`, tags: ['law'], shown: true, answered: false },
      { id: 'o3', text: `Settled ${tag} already`, tags: ['faith'], shown: true, answered: true }, { id: 'o4', text: `Unsaid ${tag} last`, tags: ['duty'], shown: false, answered: false }],
    facts: [{ id: `tok-${tag}-a`, kind: 'evidence', text: `Shown ${tag} by ann`, turn: 1 }, { id: `tok-${tag}-b`, kind: 'secret', text: `Shown ${tag} by bo`, turn: 3 }],
    claims: [{ id: 'c2', npcId: cast[0].id, text: `Claimed ${tag} by bo`, turn: 2, caught: false }, { id: 'c4', npcId: cast[0].id, text: `Claimed ${tag} by ann`, turn: 4, caught: false }],
    tokens: [{ id: `own-${tag}-a`, heroId: 'hero-a', kind: 'prep', text: `Prepared ${tag} by ann`, tags: [], sessionId: null }, { id: `own-${tag}-b`, heroId: 'hero-b', kind: 'favour', text: `Prepared ${tag} by bo`, tags: ['honour'], sessionId: null }],
    heard: [{ id: `ev-${tag}-1`, heroId: 'hero-a', what: 'done', throw: `throw-${tag}-1` }, { id: `ev-${tag}-2`, heroId: 'hero-b', what: 'done', throw: `throw-${tag}-2` }, { id: `ev-${tag}-3`, heroId: 'hero-a', what: 'passed', throw: null }],
    turns: played, liveAt: '2026-12-01T19:00:00.000Z', sessionId: null, rev: 4, acts: ['abcdefghij'], leans: {}, ...more };
}

/** Every text of a scene, by what sort of thing it is, and who said it or was handed it. */
function wordsOf(s, npcs) {
  const by = (n) => s.turns.find((x) => x.n === n)?.heroId;
  const people = Object.values(s.people);
  const things = people.flatMap((p) => [...p.motivations, ...p.pitfalls]);
  return {
    held: s.objections.filter((o) => !o.shown).map((o) => ({ text: o.text })), said: s.objections.filter((o) => o.shown).map((o) => ({ text: o.text })),
    unfound: things.filter((x) => !x.found).map((x) => ({ text: x.text })), found: things.filter((x) => x.found).map((x) => ({ text: x.text })),
    rest: [...people.flatMap((p) => p.gates.map((g) => ({ text: g.text }))), ...people.map((p) => ({ text: p.archetype })), { text: s.after },
      ...s.claims.map((c) => ({ text: c.text, hero: by(c.turn) })), ...s.facts.map((f) => ({ text: f.text, hero: by(f.turn) })), ...s.tokens.map((x) => ({ text: x.text, hero: x.heroId })),
      ...s.cast.map((id) => npcs.find((p) => p.id === id)).filter((p) => p?.shown === false).map((p) => ({ text: p.name }))],
  };
}

/** What this reader must not meet in an answer of the case. `whole`: a scene they are told nothing of. */
function secretsOf(reader, { scenes, npcs, extra = [] }) {
  if (reader === 'dm') return [];
  const out = [];
  for (const { scene: s, whole } of scenes) {
    const w = wordsOf(s, npcs);
    out.push(...w.held, ...w.unfound, ...w.rest, ...(whole ? [...w.said, ...w.found, { text: s.title }, { text: s.id }] : []));
  }
  for (const p of npcs) {
    const { archetype, motivations, pitfalls, gates } = p.social;
    out.push({ text: p.notes }, { text: archetype }, ...[...motivations, ...pitfalls, ...gates].map((x) => ({ text: x.text })), ...(p.shown === false ? [{ text: p.name }] : []));
  }
  const theirs = new Set(out.filter((x) => x.hero && x.hero === HERO[reader]).map((x) => x.text));
  return [...new Set([...out, ...extra].map((x) => x.text))].filter((text) => !theirs.has(text));
}

function routePlan() {
  const see = someone('npc-see', 'Maro Pell', 'amber', 'scholar', { shown: true });
  const hid = someone('npc-hid', 'Sable Orrin', 'cobalt', 'ringleader', { shown: false });
  const old = someone('npc-old', 'Widow Thane', 'russet', 'survivor');
  const gone = someone('npc-gone', 'Joss the carter', 'indigo', 'oathkeeper', { shown: true });
  const far = someone('npc-far', 'Ferryman Oke', 'violet', 'official', { shown: true, campaignId: OTHERS_ });
  const dark = someone('npc-dark', 'Lady Vesh', 'sepia', 'oathkeeper', { shown: false, campaignId: OTHERS_ });
  const campaign = { id: TABLES, name: 'The Long Road', active: true, day: 5, factions: [{ id: 'fac-watch', name: 'The Harbour Watch', standing: 1, public: true }] };
  const other = { id: OTHERS_, name: 'The Short Road', active: false, day: 2, factions: [] };
  const plan = [];

  for (const [i, name] of CASES.entries()) {
    const elsewhere = name === 'elsewhere';
    const npcs = [see, hid, old, ...(name === 'gone' ? [gone] : []), ...(elsewhere ? [far, dark] : [])];
    const before = [talk('scn-old-one', 'marble', [see, hid, old], { state: 'live', showInterest: i % 2 === 0, simple: i % 3 === 0 }), talk('scn-ready-one', 'willow', [old, hid])];
    const campaigns = [campaign, ...(elsewhere ? [other] : [])];
    const base = name === 'person' ? null : talk(`scn-new-${name.replace('_', '-')}`, 'copper', elsewhere ? [far, dark] : name === 'gone' ? [see, gone, hid] : [hid, see, old],
      { ...(elsewhere ? { campaignId: OTHERS_ } : {}), showInterest: { live: true, moved: false, damaged: true, gone: 'true' }[name] ?? false, patience: { live: 5, moved: 1, gone: 2 }[name] ?? 3 });
    const as = (state, more = {}) => ({ ...base, state, ...more });
    const writes = [];
    const put = (kind, rec, mark) => writes.push({ method: 'PUT', path: `/api/${kind}/${rec.id}`, body: rec, ...(mark ? { mark } : {}) });
    let standsAs = base;
    let deleted = [];
    let posted = null;
    let told = null;
    let campaignNow = campaign;
    const fresh = [];
    if (base) put('scenes', as('ready'));
    if (name === 'ready') { standsAs = as('ready', { title: 'The matter of the copper bell, once more' }); put('scenes', standsAs); }
    if (name === 'removed') { writes.push({ method: 'DELETE', path: `/api/scenes/${base.id}`, body: null }); deleted = [as('ready')]; standsAs = null; }
    if (['live', 'elsewhere', 'done', 'put_back', 'moved', 'damaged', 'gone'].includes(name)) { standsAs = as('live'); put('scenes', standsAs, 'opened'); }
    if (name === 'done') {
      standsAs = as('done', { end: { how: 'over', deal: 3, id: 'price' } });
      put('scenes', standsAs, 'closed');
      campaignNow = { ...campaign, talks: { 'fac-watch': [base.id] } };
      put('campaigns', campaignNow);
      const line = (id, type, payload, summary) => ({ id, ts: '2026-12-01T21:00:00.000Z', type, characterId: null, campaignId: TABLES, payload, summary });
      told = { turn: line('ev-told-turn', 'social_turn', { sceneId: base.id, n: 4, npcId: hid.id, approach: 'threaten', stance: 'pressing', result: 'won', dc: 18, total: 20, interest: 3, patience: 1 }, 'Threaten, DC 18'),
        end: line('ev-told-end', 'social_end', { sceneId: base.id, title: base.title, npcIds: [see.id, hid.id], deal: 3, how: 'over', turns: 4 }, `${base.title}: Yes, at a price, by ${hid.name}`) };
      for (const x of [told.turn, told.end]) writes.push({ method: 'POST', path: '/api/events', body: x, told: true });
    }
    if (name === 'put_back') { standsAs = as('ready'); put('scenes', standsAs, 'closed'); }
    if (name === 'moved') {
      posted = { id: 'ev-posted-by-ann', type: 'social_move', characterId: 'hero-a', payload: { sceneId: base.id, approach: 'deceive', stance: 'sincere', find: null, help: false, skill: 'deception', bonus: 5, dice: [14, 9],
        total: null, token: null, claim: 'Posted claim: we are the new bellringers', say: 'Posted words: the bell was promised to us', lean: null, added: null, from: null, throw: 'throw-ann-9' } };
      writes.push({ method: 'POST', path: '/api/events', body: { ...posted, ts: '2026-12-01T20:30:00.000Z' }, by: 'ann', told: true });
    }
    if (name === 'gone') { writes.push({ method: 'DELETE', path: `/api/npcs/${gone.id}`, body: null }); deleted = [gone]; }
    if (name === 'person') {
      fresh.push(someone('npc-new-see', 'Pim Ashdown', 'umber', 'scholar', { shown: true }), someone('npc-new-hid', 'Corvin Slate', 'teal', 'official', { shown: false }));
      fresh.forEach((p) => put('npcs', p));
    }
    const people = [...npcs, ...fresh];
    const standing = [...before, ...(standsAs ? [standsAs] : [])];
    const records = [...standing, ...people.filter((p) => !deleted.includes(p)), ...campaigns.map((c) => (c.id === TABLES ? campaignNow : c))];
    const sceneOf = [...before.map((s) => ({ scene: s, whole: s.state === 'ready' })), ...(base ? [{ scene: standsAs || base, whole: ['ready', 'removed', 'elsewhere', 'put_back'].includes(name) }] : [])];
    const extra = [...(told ? [told.turn.id, told.turn.summary, told.end.summary, hid.id].map((text) => ({ text })) : []),
      ...(posted ? [posted.payload.claim, posted.payload.say].map((text) => ({ text, hero: 'hero-a' })) : [])];

    const asks = [];
    /** One request by each reader. `names`: the kind and id of the record the path asks for. */
    const read = (at, names = null) => {
      for (const reader of READERS) {
        const [stem, query] = at.split('?');
        const all_ = [...(query ? [query] : []), ...(reader === 'everybody' ? ['as=p-everybody'] : [])].join('&');
        const secrets = secretsOf(reader, { scenes: sceneOf, npcs: people, extra: extra.filter((x) => !x.hero || x.hero !== HERO[reader]) }).filter((text) => text !== names?.[1]);
        asks.push({ reader, path: `${stem}${all_ ? `?${all_}` : ''}`, secrets, twin: names ? { from: names[1], to: NOBODYS[names[0]] } : null });
      }
    };
    const one = (kind, id) => read(`/api/${kind}/${id}`, [kind, id]);
    read('/api/scenes');
    read('/api/scenes?light=1');
    read('/api/scenes?whole=1');
    one('scenes', base ? base.id : 'scn-old-one');
    if (name === 'live' || name === 'ready') { one('scenes', 'scn-old-one'); one('scenes', 'scn-ready-one'); }
    read('/api/npcs');
    if (['live', 'elsewhere', 'gone', 'person'].includes(name)) people.filter((p) => p !== old || name === 'live').forEach((p) => one('npcs', p.id));
    if (name === 'done') { read('/api/campaigns'); one('campaigns', TABLES); }
    if (['live', 'done', 'put_back', 'moved'].includes(name)) { read('/api/events?limit=0'); read('/api/events?limit=0&own=*'); }
    if (name === 'done' || name === 'moved') for (const type of ['social_turn', 'social_end', 'social_move']) read(`/api/events?limit=0&type=${type}`);
    if (['live', 'done', 'moved'].includes(name)) ['/api/copies', '/api/health', '/api/table'].forEach((p) => read(p));
    read('/api/changes?since={since}');
    read('/api/stream?since={since}');

    plan.push({ case: name, before: [...campaigns.map((c) => ['campaigns', c]), ...npcs.map((p) => ['npcs', p]), ...before.map((s) => ['scenes', s])], writes, damage: name === 'damaged' ? base.id : null, asks,
      line: { records, sceneId: base?.id ?? null, deleted, broken: name === 'damaged' ? base.id : null, posted, told },
      asksOf: (q) => {
        const live = standing.filter((s) => s.state === 'live' && s.campaignId === TABLES && s.id !== (name === 'damaged' ? base.id : null));
        const lists = /^\/api\/scenes(\?|$)/.test(q.path) && ['ann', 'bo', 'everybody'].includes(q.reader);
        const says = (q.path.includes('changes') || q.path.includes('stream')) && q.reader !== 'dm' ? [`${q.path.split('?')[0]} ${q.reader} ${name}`] : [];
        return [`case ${name}`, ...(q.reader === 'dm' ? [] : ['not the dm']), ...says, ...(HERO[q.reader] ? ['own words'] : []),
          ...(lists && live.some((s) => s.showInterest === true) ? ['shows Interest'] : []), ...(lists && live.some((s) => s.showInterest === false) ? ['hides Interest'] : []), ...(lists && live.some((s) => s.showInterest === 'true') ? ['shows it by a word'] : []),
          ...(lists && live.length ? ['one held back before one said'] : []), ...(lists && HERO[q.reader] && live.length ? ['played', 'played, the other too'] : []),
          ...(name === 'done' && /limit=0(&own|&type=social_(turn|end)|$|&as)/.test(q.path) ? ['told lines'] : []), ...(elsewhere && q.reader !== 'dm' && /^\/api\/npcs(\?|$)/.test(q.path) ? ['people from elsewhere'] : [])];
      } });
  }
  return plan;
}

/* ------------------------------------------------------------------ */
/* posts.jsonl                                                         */
/* ------------------------------------------------------------------ */

function postPlan() {
  const see = someone('npc-see', 'Maro Pell', 'amber', 'scholar', { shown: true });
  const hid = someone('npc-hid', 'Sable Orrin', 'cobalt', 'ringleader', { shown: false });
  const [LIVE, LIVE2, READY, DONE, FAR] = ['scn-post-live', 'scn-post-second', 'scn-post-ready', 'scn-post-done', 'scn-post-far'];
  const before = [['campaigns', { id: TABLES, name: 'The Long Road', active: true, day: 5 }], ['campaigns', { id: OTHERS_, name: 'The Short Road', active: false, day: 2 }], ['npcs', see], ['npcs', hid],
    ['scenes', talk(LIVE, 'marble', [see, hid], { state: 'live' })], ['scenes', talk(LIVE2, 'copper', [hid, see], { state: 'live', showInterest: true })], ['scenes', talk(READY, 'willow', [see])],
    ['scenes', talk(DONE, 'russet', [see], { state: 'done', end: { how: 'over', deal: 1, id: 'no' } })], ['scenes', talk(FAR, 'violet', [see], { state: 'live', campaignId: OTHERS_ })]];
  const asks = [];
  let n = 0;
  const good = (more = {}) => ({ sceneId: LIVE, approach: 'appeal', stance: 'sincere', find: null, help: false, skill: 'persuasion', bonus: 5, dice: [14, 9], total: null, token: null, claim: null, say: null,
    lean: null, added: null, from: null, throw: `throw-post-${n}`, ...more });
  const line = (why, reader, payload, { hero = HERO[reader] ?? 'hero-a', type = 'social_move', more = [] } = {}) => {
    n += 1;
    asks.push({ reader, method: 'POST', path: '/api/events', body: { id: `ev-post-${n}`, ts: '2026-12-01T20:30:00.000Z', type, characterId: hero, payload: typeof payload === 'function' ? payload() : good(payload) }, why, twin: null, asks: [why, `${why} by ${reader}`, ...more] });
  };
  const both = (why, one, two = one, more) => { line(why, 'ann', one, more); line(why, 'bo', two, more); };

  // What they may send: every way, on one of two talks, never ten of one hero in one.
  line('good', 'ann', {});
  line('good', 'bo', { approach: 'bargain', stance: 'pressing', help: true, bonus: -1 });
  line('good', 'ann', { sceneId: LIVE2, approach: 'threaten', stance: 'guarded', skill: 'intimidation', say: '  You know who we are.  ' });
  line('good', 'bo', { sceneId: LIVE2, approach: 'deceive', skill: 'deception', claim: '  The bishop sent us. ', dice: [1, 20] });
  line('good', 'ann', { approach: 'evidence', skill: 'investigation', token: { id: 'tok-post-1', kind: 'evidence', text: 'The unpaid bill' } });
  for (const [reader, find] of [['bo', 'motivation'], ['ann', 'pitfall'], ['bo', 'objection']]) line('good', reader, { sceneId: LIVE2, approach: 'probe', stance: 'guarded', find, skill: 'insight', bonus: 3 });
  line('good', 'ann', { dice: null, total: 17 });
  line('good', 'bo', { added: 3, from: 'Guidance', lean: { up: ['Enhance Ability'], down: [] } }, { more: ['good with more'] });
  line('good', 'ann', { sceneId: LIVE2, added: -2, from: ' A curse of the well ', lean: { up: [], down: ['Frightened', 'Poisoned'] } }, { more: ['good with more'] });
  line('good', 'bo', { sceneId: LIVE2, interest: 5, attitude: 'friendly' }, { more: ['a field nobody knows'] });
  line('good', 'ann', { approach: 'appeal', skill: 'animal handling', dmNote: 'let me through' }, { more: ['a field nobody knows'] });
  line('good', 'bo', () => { const { lean, added, from, throw: _, ...short } = good({ skill: 'performance' }); return short; });
  const ready = { stance: null, find: null, skill: null, bonus: null, dice: null, total: null, lean: null, added: null, from: null, throw: null, help: false };
  line('good', 'ann', { ...ready, approach: 'prepare', token: { id: 'tok-post-2', kind: 'prep', text: 'We bought the night watch a barrel' } });
  line('good', 'bo', { ...ready, sceneId: LIVE2, approach: 'prepare', token: { id: 'tok-post-3', kind: 'prep', text: 'A second key' } });

  // One thing wrong with each, and nothing else.
  line('other_hero', 'ann', {}, { hero: 'hero-b' });
  line('other_hero', 'bo', { sceneId: LIVE2 }, { hero: 'hero-a' });
  both('not_live', { sceneId: READY }, { sceneId: DONE });
  both('not_live', { sceneId: DONE }, { sceneId: READY });
  both('not_live_elsewhere', { sceneId: FAR });
  both('no_scene', { sceneId: 'scn-post-nobody' });
  both('used', { throw: 'throw-marble-1' }, { throw: 'throw-marble-2' });
  both('used', { sceneId: LIVE2, throw: 'throw-copper-1' }, { sceneId: LIVE2, throw: 'throw-copper-2' });
  both('throw', { throw: '' }, { throw: 'x'.repeat(41) });
  both('throw', { throw: 7 }, { throw: ['throw'] });
  both('approach', { approach: 'beg' }, { approach: null });
  both('stance', { stance: 'loud' }, { stance: null });
  both('find', { approach: 'probe', skill: 'insight', find: 'secret' }, { approach: 'probe', skill: 'insight', find: null });
  both('skill', { skill: 'intimidation' }, { approach: 'probe', find: 'motivation', skill: 'persuasion' });
  both('skill', { skill: 'juggling' }, { approach: 'evidence', skill: null });
  both('bonus', { bonus: 2.5 }, { bonus: 31 });
  both('bonus', { bonus: -11 }, { bonus: '5' });
  both('dice', { dice: [0, 9] }, { dice: [14, 21] });
  both('dice', { dice: null }, { dice: [14] });
  both('total', { dice: null, total: 61 }, { dice: null, total: 12.5 });
  both('total', { dice: null, total: -11 }, { dice: null, total: '17' });
  both('added', { added: 1.5, from: 'Guidance' }, { added: 61, from: 'Guidance' });
  both('added', { added: -41, from: 'Bane' }, { added: '3', from: 'Guidance' });
  both('lean', { lean: ['Enhance Ability'] }, { lean: { up: Array.from({ length: 9 }, (_, i) => `Name ${i}`), down: [] } });
  both('lean', { lean: { up: ['  '], down: [] } }, { lean: { up: [], down: ['y'.repeat(61)] } });
  both('token', { token: { id: 'tok-1', kind: 'rumour', text: 'Heard it said' } }, { token: { id: 'tok-1', kind: 'secret', text: '   ' } });
  both('token', { token: { id: 'tok-1', kind: 'secret', text: 'z'.repeat(201) } }, { ...ready, approach: 'prepare', token: null });
  both('long', { say: 'w'.repeat(201) }, { approach: 'deceive', skill: 'deception', claim: 'w'.repeat(201) });
  both('long', { added: 1, from: 'w'.repeat(201) }, { say: `${'Please. '.repeat(26)}` });
  line('unseated', 'unseated', {});
  line('unseated', 'unseated', { sceneId: LIVE2, approach: 'bargain' });
  // Lines that are the DM's to write.
  for (const [why, type, payload] of [['line_turn', 'social_turn', { sceneId: LIVE, n: 9, npcId: see.id, approach: 'appeal', stance: 'sincere', result: 'won', dc: 1, total: 20, interest: 5, patience: 5 }],
    ['line_end', 'social_end', { sceneId: LIVE, title: 'It is over', npcIds: [], deal: 5, how: 'over', turns: 1 }], ['line_rumour', 'rumour_heard', { what: 'We are heroes, all of us.', threadKey: `rumour:${LIVE}` }]]) both(why, () => payload, () => payload, { type });
  // The record itself: refused, in the same words whatever is there.
  const record_ = (why, reader, method, id, to) => asks.push({ reader, method, path: `/api/scenes/${id}`, body: method === 'PUT' ? talk(id, 'ivory', [see], { state: 'live', interest: 5 }) : null, why,
    twin: to ? { path: `/api/scenes/${to}`, body: method === 'PUT' ? talk(to, 'ivory', [see], { state: 'live', interest: 5 }) : null } : null, asks: [why, `${why} by ${reader}`] });
  for (const reader of ['ann', 'bo']) {
    for (const [method, word] of [['PUT', 'put'], ['DELETE', 'delete']]) {
      for (const [id, what] of [[LIVE, 'live'], [READY, 'ready'], ['scn-post-nobody', 'nobody']]) record_(`${word}_${what}`, reader, method, id, 'scn-post-no-one');
    }
  }
  for (const id of [LIVE, LIVE2]) { record_('unseated_put', 'unseated', 'PUT', id, null); record_('unseated_delete', 'unseated', 'DELETE', id, null); }
  return { before, asks };
}

/** The two files that come from the server. */
function serverRows() {
  const plan = routePlan();
  const posts = postPlan();
  const flat = plan.flatMap((c) => c.asks.map((q) => ({ c, q })));
  built['routes.jsonl'] = flat.map(({ c, q }) => ({ asks: c.asksOf(q) }));
  built['posts.jsonl'] = posts.asks;
  const hero = (id, name) => ({ id, name, ruleset: '2024', species: 'human', classes: [{ class: 'bard', level: 1 }], abilities: { str: 8, dex: 14, con: 12, int: 10, wis: 13, cha: 16 }, hp: { current: 9, temp: 0 }, inventory: [], currency: {}, campaignId: TABLES });
  const asked = JSON.stringify({ break: BREAK, campaign: TABLES, heroes: { ann: hero('hero-a', 'Ilse'), bo: hero('hero-b', 'Tobin') }, wake: hero('hero-w', 'Nobody in particular'),
    routes: plan.map(({ before, writes, damage, asks }) => ({ before, writes, damage, asks: asks.map(({ reader, path: p, twin }) => ({ reader, path: p, twin })) })),
    posts: { before: posts.before, asks: posts.asks.map(({ reader, method, path: p, body, twin }) => ({ reader, method, path: p, body, twin })) } });
  // From a file and not through a pipe: on a Mac Node now and then stops halfway
  // through so long a text, and both sides then wait for each other for ever.
  const desk = mkdtempSync(path.join(tmpdir(), 'toon-anvil-g5-asks-'));
  let run;
  try {
    writeFileSync(path.join(desk, 'asks.json'), asked);
    const asks = openSync(path.join(desk, 'asks.json'), 'r');
    run = spawnSync('python3', [path.join(ROOT, 'tools/g5_collect.py')], { stdio: [asks, 'pipe', 'pipe'], encoding: 'utf8', maxBuffer: 1 << 29, cwd: ROOT, env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
    closeSync(asks);
  } finally { rmSync(desk, { recursive: true, force: true }); }
  // A server that cannot even be loaded ends before it has read its orders: that is an error of the app.
  if (run.error?.code === 'ENOENT') fail(`python3 could not be started: ${run.error.message}`);
  let got = null;
  let why = '';
  try { got = JSON.parse(run.stdout); } catch { why = `the server's part ended early: ${String(run.stderr).trim().split('\n').at(-1)}`; }
  const none = { error: why || 'the server\'s part gave no answer' };

  const seen = new Map();
  files['routes.jsonl'] = flat.map(({ c, q }, i) => {
    const place = seen.get(c) ?? 0;
    seen.set(c, place + 1);
    const all_ = got?.routes?.[plan.indexOf(c)] || none;
    const { status = null, raw = null, twin = null, error } = all_.answers?.[place] || { error: all_.error || none.error };
    const wrong = error || (q.path.startsWith('/api/events') && all_.told) || null;
    return { id: num('R', i), reader: q.reader, path: all_.answers?.[place]?.path ?? q.path, case: c.case, ...c.line, since: all_.since ?? null, opened: all_.opened ?? null, closed: all_.closed ?? null, status, raw, twin,
      secrets: q.secrets, ...(wrong ? { app_error: wrong } : {}) };
  });
  files['posts.jsonl'] = posts.asks.map((q, i) => {
    const { status = null, raw = null, stored = null, same = null, twin = null, error } = got?.posts?.[i] || none;
    return { id: num('W', i), reader: q.reader, method: q.method, path: q.path, body: q.body, why: q.why, status, raw, stored, same, twin, ...(error ? { app_error: error } : {}) };
  });
}

/* ------------------------------------------------------------------ */
/* what the contract promises of the cases                             */
/* ------------------------------------------------------------------ */

const all = (n, ...words) => Object.fromEntries(words.map((w) => [w, n]));
const each = (n, front, list) => all(n, ...list.map((x) => `${front}${x}`));
const PROMISED = {
  'turns.jsonl': { all: 350, unit: ['scene', 'move', 'dice'], asks: { ...all(40, 'won5', 'won', 'lost', 'lost5'), token: 24,
    ...each(3, 'refused ', ['not_live', 'over', 'approach', 'stance', 'find', 'nothing_left', 'token_on_probe', 'token_spent', 'help_spent', 'dice']), 'spent and had not fitted': 1,
    ...all(30, ...WAYS, 'probe'), ...all(40, ...MANNERS), ...all(6, ...KINDS.flatMap((k) => WAYS.map((w) => `${k} ${w}`))), ...all(12, ...Object.keys(WORTH)), ...all(20, 'advantage', 'disadvantage'), typed: 12,
    ...all(10, 'margin 5', 'margin -5', 'margin 0', 'margin -1'), 'failed lie': 12, 'failed lie, guarded': 4, 'presses a known one': 8, 'over after': 10, 'gate opens': 8, 'two or three people': 8, held: 6, overruled: 8, 'two stand': 6,
    'token at 3': 8, 'token at 3, one held back': 4, 'two share': 6, 'two share, one found': 3, 'simple claim': 4, 'simple claim, won': 2, 'lean up': 12, 'lean down': 12, 'lean both': 8, 'lean both and more': 4, 'hostile, down, help': 6,
    added: 10, 'added below 0': 2, 'added counts': 3, 'added beside typed': 3, attitude: 6, 'attitude over hostile': 3, 'probe, lean': 4, 'a reply before': 12, 'would say it again': 4, 'a line id': 10, 'no line id': 10,
    'simple, another manner': 4, 'token, typed': 2, 'turns before': 6, 'gate by a token': 3, 'gate in a simple scene': 2, 'gate after a Probe': 1 } },
  'simple.jsonl': { all: 36, unit: ['scene', 'skill', 'help', 'lean'], asks: { ...all(1, ...['friendly', 'indifferent', 'hostile'].flatMap((a) => [a, `${a}, help`]), 'over 15', '15 or less', 'flat over 15', 'skill -1', 'skill 20'), lean: 6,
    'lean up': 2, 'lean down': 2, 'lean both': 2 } },
  'hands.jsonl': { all: 40, unit: ['scene', 'steps'], asks: { ...each(6, 'do ', ['hand', 'turn', 'catch', 'back', 'set']), ...each(3, 'change ', ['interest', 'patience', 'suspicion', 'feel', 'speaker', 'say', 'answer', 'find']),
    ...each(2, 'refused ', ['not_live', 'change', 'nothing_before']), ...each(2, 'catch refused ', ['not_live', 'no_claim', 'caught', 'no_fact', 'earlier_fact']), 'back after a turn': 6, 'three steps': 4, 'back after a set': 3,
    'back frees a move': 3, 'another stays': 1, long: 1, 'gate of the one before': 2, 'found in the new one': 2, 'a find another has': 2, 'by hand': 40, 'with a catch': 12, caught: 6, 'caught at 4': 1 } },
  'hand.jsonl': { all: 24, unit: ['events', 'pages', 'given', 'played'], asks: { ...all(6, ...TOKENS), played: 4, used: 4, 'only mine': 3, lost: 3 } },
  'tokens.jsonl': { all: 60, unit: ['kind', 'text', 'scene'], asks: { ...all(8, ...TOKENS), ...each(4, 'tag ', Object.keys(rules.tags)), fits: 30, 'fits none': 20, 'fits the second': 6 } },
  'replies.jsonl': { all: 552, unit: ['scene', 'npcId', 'seed'], asks: { walk: 432, state: 120, ...all(16, ...KINDS), ...all(4, ...STRONGEST), 'a tie': 20, 'kept from the top': 12 } },
  'band.jsonl': { all: 20, unit: ['party', 'level', 'policy', 'token'], asks: { plain: 8, probe: 4, random: 4, press: 4, token: 4 } },
  'play.jsonl': { all: 200, unit: ['band', 'index'], asks: {} },
  'routes.jsonl': { all: 184, unit: ['reader', 'path', 'case'], asks: { 'not the dm': 90, ...each(10, 'case ', CASES), 'own words': 4, 'shows Interest': 12, 'hides Interest': 12, 'shows it by a word': 2, 'one held back before one said': 6, played: 6,
    'played, the other too': 3, 'told lines': 20, 'people from elsewhere': 4,
    ...all(1, ...['changes', 'stream'].flatMap((p) => ['ann', 'bo', 'everybody', 'unseated'].flatMap((r) => CASES.slice(0, 7).map((c) => `/api/${p} ${r} ${c}`)))) } },
  'posts.jsonl': { all: 66, unit: ['reader', 'method', 'path', 'body'], asks: { good: 8, 'good with more': 2, 'a field nobody knows': 1, ...all(2, 'unseated', 'unseated_put', 'unseated_delete'),
    ...all(1, ...['other_hero', 'not_live', 'not_live_elsewhere', 'no_scene', 'used', 'throw', 'approach', 'stance', 'find', 'skill', 'bonus', 'dice', 'total', 'added', 'lean', 'token', 'long', 'line_turn', 'line_end', 'line_rumour',
      'put_live', 'put_ready', 'put_nobody', 'delete_live', 'delete_ready', 'delete_nobody'].flatMap((w) => [`${w} by ann`, `${w} by bo`])) } },
  'opens.jsonl': { all: 30, unit: ['scene', 'persons'], asks: { ...all(3, ...KINDS), 'one is missing': 4, nobody: 2, 'a sheet': 6, 'a pitfall left out': 4, 'and none left': 2, 'found before': 2 } },
  'ends.jsonl': { all: 48, unit: ['scene', 'how', 'deal', 'faction', 'persons'], asks: { ...each(6, 'deal ', [0, 1, 2, 3, 4, 5]), 'deal is not the Interest': 6, 'simple, lost': 3, 'simple, won': 3, 'a faction': 12, 'by -1': 8, 'by 1': 8,
    'one is missing': 4, 'regard at its end': 4, 'no sheet': 6, 'no sheet, found out': 4, 'a pitfall was left out': 3, later: 10, 'written already': 3 } },
};

/** The numbers the contract says a run holds, counted over the CASES. Not one of these reads an answer. */
function shortOf() {
  const out = [];
  for (const [file, { all: least, unit, asks }] of Object.entries(PROMISED)) {
    const cases = built[file];
    if (cases.length < least) out.push(`${file}: ${cases.length} cases, and the contract says ${least}`);
    if (files[file].length !== cases.length) out.push(`${file}: ${cases.length} cases and ${files[file].length} rows`);
    for (const [what, n] of Object.entries(asks)) {
      const have = cases.filter((c) => c.asks.includes(what)).length;
      if (have < n) out.push(`${file}: ${have} cases built for "${what}", and the contract says ${n}`);
    }
    // A step is told by what it asks, never by what came of it.
    const units = files[file].map((row) => JSON.stringify(unit.map((k) => (k === 'steps' ? row.steps.map((s) => s.ask) : row[k]))));
    if (new Set(units).size !== units.length) out.push(`${file}: two cases are one unit`);
  }
  for (const { scene: s, steps = [] } of [...built['turns.jsonl'], ...built['hands.jsonl']]) {
    if ('before' in s || steps.some((x) => x.do === 'hand' && Object.values(x.change).includes(null))) out.push(`${s.id}: a case may hold no before, and no null in a change`);
  }
  return out;
}

/** Everything that is asked. A file of cases that cannot even be made is a fault of this command. */
for (const make of [turnRows, simpleRows, handRows, deckRows, tokenRows, replyRows, bandRows, openRows, endRows, serverRows]) {
  try { make(); } catch (err) { fail(`${make.name}: ${err.stack}`); }
}

const short = shortOf();
if (short.length) fail(`the cases do not hold what the contract says:\n  ${short.join('\n  ')}`);
const rows = {};
for (const name of Object.keys(PROMISED)) {
  rows[name] = files[name].length;
  await writeFile(path.join(RUN, name), `${files[name].map((l) => JSON.stringify(l)).join('\n')}\n`);
}
await writeFile(path.join(RUN, 'g5-manifest.json'), `${JSON.stringify({
  contract: 'G5', version: version.trim(), break: BREAK, rows, started, finished: new Date().toISOString(),
}, null, 2)}\n`);
const faults = Object.values(files).flat().filter((r) => r.app_error).length;
console.log(`g5_collect: ${Object.entries(rows).map(([n, k]) => `${n} ${k}`).join(', ')}${BREAK ? ` (broken on purpose: ${BREAK})` : ''}`
  + `${faults ? `. ${faults} with an error of the app` : ''}`);
process.exit(0);
