/**
 * A TALK, on the Stage: the DM's panel for a social scene, from getting it
 * ready to how it ends, and the fields for it in the World book.
 *
 * The rules are in core/social.js and what is saved in core/scenes.js. Nothing
 * here moves a clock, a feeling or a person by itself: it says what a move would
 * come to, and the DM presses.
 *
 * A PRESS WHOSE ANSWER WAS LOST IS THE SAME PRESS. Each has a mark (`act`) and
 * keeps it, with the dice that fell for it, until what became of it is known:
 * by its answer, or by a later read of the talk that has the mark in it. What
 * is drawn is what the store said last, never what was tried.
 *
 * NO FEELING IS EVER A NUMBER HERE. And no field is type="number": the first of
 * those on the Stage is the damage field, and has to stay it.
 */

import { cap, el, getState, inWords as listed, repaint, savedField, selfPainting, sign, sources, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { derive } from '../../core/derive.js';
import { roll } from '../../core/dice.js';
import { getContext, logAfter, logOf } from '../../core/events.js';
import { cryptoRng } from '../../core/rng.js';
import * as session from '../../core/session.js';
import { castOf, setShown, writePerson } from '../../core/campaign.js';
import { standingWords } from '../../core/regard.js';
import { tiesOf } from '../../core/ties.js';
import { capabilities, dealFor, generateText, goesOut, onTerms } from '../../core/providers.js';
import {
  attitudeOf, byHand, catchClaim, cueAsk, cueFor, cueKept, cueTooLong, endOf, hidden, inWords, isOver, openScene, playTurn, preview, rankReplies,
  readShort, standing, tagsOf, takeBack, bandOf,
} from '../../core/social.js';
import {
  changeScene, finish, goLive, handOf, lift, mayPrepare, moveFor, newScene, noWordsWhy, ownRoll, passMove, soundScene, talkWords, useMove, waiting,
} from '../../core/scenes.js';
import { talkHelps, withHelps } from '../../core/talkhelp.js';
import { oneAtATime, secondTap } from '../../ui/taps.js';
import { homeOf } from './trades.js';
import { along, textsOfBook } from './voice.js';

const LONG = 200;
const TITLE = 120;
const GATHER_MS = 400;
const LAST_TIME_MS = 12 * 3600 * 1000;
const NOT_SAVED = 'Not saved. Try again.';
const FINDS = [['motivation', 'What moves them'], ['pitfall', 'What puts them off'], ['objection', 'What they are not saying']];
const OF_HAND = ['secret_learned', 'secret_used', 'promise_kept', 'encounter_end'];
const MOODS = [['', 'as they are'], ['friendly', 'Friendly'], ['indifferent', 'Neither for nor against'], ['hostile', 'Hostile']];
const RESULTS = { won5: 'a great success', won: 'a success', lost: 'a failure', lost5: 'a bad failure', token: 'an answer without a roll' };
const REFUSED = {
  not_live: 'This talk is over.', over: 'This talk has run its course. End it, or give them more patience.', approach: 'Pick a way to go on.',
  stance: 'Pick a manner.', find: 'Say what the Probe is after.', nothing_left: 'There is nothing of that sort left. It costs nothing.',
  token_on_probe: 'Nothing is played with a Probe.', token_spent: 'That was played already.', help_spent: 'Somebody has helped already. That counts once in a talk.',
  dice: 'That is no total.', change: 'That does not go now.', nothing_before: 'There is nothing to take back.', nobody: 'Nobody in this talk is there any more.',
  not_ready: 'This talk is on already, or over.', caught: 'That has come out already.', no_claim: 'That is not in this talk.', no_fact: 'That is not in this talk.',
  other_live: 'Another talk is on. End that one first.', due: 'The last talk is not all written down. Try that again first, or leave it.',
  other_turn: 'Another turn came since. Nothing was taken back.', other_speaker: 'You are talking to somebody else by now. Nothing was changed.',
  earlier_fact: 'That was shown before the claim.', used: 'The other screen used that already.', newer: 'They have changed it. Look again.',
};

const randomText = () => [...crypto.getRandomValues(new Uint8Array(10))].map((b) => 'abcdefghijkmnpqrstuvwxyz23456789'[b % 32]).join('');
const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const isTotal = (n) => Number.isInteger(n) && n >= -10 && n <= 60;
const clean = (s) => String(s ?? '').trim();
const sessionNow = () => getContext().sessionId || session.current()?.sessionId || null;

/* ------------------------------------------------------------------ */
/* what is known                                                       */
/* ------------------------------------------------------------------ */

let rules = null;
let noWords = false;
let rows = [];                // every talk as the store last gave it, damaged ones too
let moves = [];               // the lines the phones sent
let used = [];                // the features they used on somebody in a talk
let people = [];              // everybody of `npcs`
let home = null;              // whose talks: a campaign's id, or null
let camp = null;              // that campaign's record
let local = false;            // a model on this computer that writes
let reading = null;
let again = false;
let saves = 0;                // how often a save has told of a talk: a list asked for before that is an older one

const ours = () => rows.filter((s) => !s._error && (s.campaignId || null) === home);
const talk = (id) => rows.find((s) => s.id === id);
const byAge = (a, b) => String(a.liveAt || '').localeCompare(String(b.liveAt || ''));
const liveOnes = () => ours().filter((s) => s.state === 'live').sort(byAge);
const person = (id) => people.find((p) => p.id === id);
const nameOf = (scene, id) => scene.people?.[id]?.name || person(id)?.name || 'Somebody who is gone';
const heroes = () => (getState().characters || []).filter((c) => !c._error);
const heroName = (id) => heroes().find((c) => c.id === id)?.name || 'A hero who is gone';

/** A talk as it is saved now, in place of the one there was. */
function take(scene) {
  if (!scene?.id) return;
  saves += 1;
  const now = scene._error ? scene : soundScene(scene);
  rows = rows.some((s) => s.id === now.id) ? rows.map((s) => (s.id === now.id ? now : s)) : [...rows, now];
  settleMarks();
  if (bag?.list) fillBag();
}

/** One that is there no more. */
function drop(id) {
  saves += 1;
  rows = rows.filter((s) => s.id !== id);
}

/**
 * Read the talks and what the phones have sent, and draw the panel when it is
 * another. One read at a time; news that comes in meanwhile asks for one more.
 * `everybody`: all the people, when the screen has just read them.
 */
export function readTalks(campaign, everybody = null) {
  home = homeOf(campaign);
  if (everybody) people = everybody;
  if (camp?.id !== home || campaign?.id === home) camp = campaign?.id === home ? campaign : null;
  if (reading) { again = true; return reading; }
  reading = (async () => {
    const was = said();
    do {
      again = false;
      // eslint-disable-next-line no-await-in-loop
      await readOnce();
    } while (again);
    if (said() !== was) paintTalks();
  })().finally(() => { reading = null; });
  return reading;
}

const said = () => JSON.stringify([rows, moves, used, home, noWords, Boolean(rules), people.map((p) => [p.id, p.name, p.shown, p.updatedAt])]);

async function readOnce() {
  const before = saves;
  await Promise.all([
    rules ? null : talkWords().then((r) => { rules = r; noWords = !r; }, () => { noWords = true; }),
    db.list('scenes').then((all) => {
      // Something was saved since it was asked for: this window is not told of that again, so it asks once more.
      if (saves !== before) { again = true; return; }
      rows = all.map((s) => (s._error ? s : soundScene(s)));
      settleMarks();
    }, () => {}),
    logOf(['social_move']).then((all) => { moves = all; }, () => {}),
    logOf(['spell_cast', 'homebrew_trigger']).then((all) => { used = all.filter((e) => e.payload?.talk); }, () => {}),
    people.length ? null : db.list('npcs').then((all) => { people = all; }, () => {}),
    home && !camp ? db.get('campaigns', home).then((c) => { camp = c || null; }, () => {}) : null,
    bag?.list ? fillBag() : null,
  ]);
  // Not waited for: it asks other programs whether they are there.
  capabilities().then((c) => {
    const deal = dealFor(c, 'social_cue');
    if (local !== Boolean(deal && !goesOut(deal))) { local = !local; paintTalks(); }
  }, () => {});
}

// The picture over the talk (talk-web.js) has whoever speaks in the middle.
const paintTalks = () => { repaint('data-talk'); repaint('data-talk-web'); repaint('data-lines'); };
/** Who is on stage: the id of the one who speaks in the talk that is on, or null. */
export const onStage = () => liveOnes()[0]?.speaker || null;

/** An end changes the people and a faction. This window is not told of what it saved itself. */
async function lookAgainAtPeople() {
  await Promise.all([db.list('npcs').then((all) => { people = all; }, () => {}),
    home ? db.get('campaigns', home).then((c) => { camp = c || camp; }, () => {}) : null]);
}

/* ------------------------------------------------------------------ */
/* a press                                                             */
/* ------------------------------------------------------------------ */

const marks = new Map();      // what was pressed -> { act, scene, ...what fell for it }: its fate is not known yet
const failed = new Map();     // what was pressed -> { scene, words, again }
const busy = new Set();       // the talks something is being saved for

/** A press that is in the stored talk after all is done: the next one like it is a new one. */
function settleMarks() {
  for (const [what, m] of marks) {
    if (!talk(m.scene)?.acts?.includes(m.act)) continue;
    marks.delete(what);
    // It said "Not saved", and it was: what it was made of is not to be played once more by the same thumb.
    if (failed.delete(what) && m.fell) { emptyDraft(m.scene); toast('That turn was saved after all.', 'ok'); }
  }
}

/**
 * Save one press. `work(mark)` does it, under `mark.act`, and gives the talk as
 * it is stored, or { scene, refused }. True when it is in; else the panel says so and
 * offers the same press again.
 */
async function press(id, what, work, { tap = `talk:${id}`, first = {} } = {}) {
  const key = `${id}|${what}`;
  const run = () => oneAtATime(tap, async () => {
    if (!marks.has(key)) marks.set(key, { act: randomText(), scene: id, ...first });
    failed.delete(key);
    busy.add(id);
    paintTalks();
    let good = false;
    try {
      const mark = marks.get(key);
      const out = await work(mark);
      const scene = out && 'scene' in out ? out.scene : out;
      marks.delete(key);
      if (scene) take(scene);
      if (scene?.state === 'done') await lookAgainAtPeople();
      const no = out?.refused || mark.refused;
      if (out?.gone?.length) toast(`${listed(out.gone)} ${out.gone.length > 1 ? 'were' : 'was'} removed. How they feel is not kept.`, 'warn');
      if (no) toast(REFUSED[no] || 'That does not go now.', 'warn');
      good = !no;
    } catch (err) {
      if (err.stored) take(err.stored);
      if (err.stored?.state === 'done') await lookAgainAtPeople();
      if (err.status === 404) { drop(id); toast('That talk is gone.', 'warn'); marks.delete(key); }
      // It may be in all the same. The mark stays, so the same press again does nothing twice.
      else failed.set(key, { scene: id, words: !err.why && !err.status && /written down/.test(err.message) ? err.message : NOT_SAVED, again: run });
    } finally { busy.delete(id); }
    paintTalks();
    return good;
  });
  return run();
}

/**
 * A change of the talk, worked out on what is stored. `fn(now, mark)` gives
 * { scene, refused } as the engine does. When the stored talk has the mark
 * already, it is not asked at all.
 */
const change = (id, what, fn, how = {}) => press(id, what, (mark) => {
  mark.refused = null;
  return changeScene(talk(id), (now) => {
    const out = fn(now, mark);
    mark.refused = out.refused || null;
    return out.refused ? now : out.scene;
  }, { act: mark.act });
}, how);
/** The same for what the engine does not know: the ticks, the tokens. */
const lay = (id, what, fn, how) => change(id, what, (now) => ({ scene: fn(now), refused: null }), how);

/** One line in the DM's Story for a turn. It costs the talk nothing when it is lost. */
function tellTurn(scene, t) {
  if (!t) return null;
  return logAfter('social_turn', { sceneId: scene.id, n: t.n, npcId: scene.speaker, approach: t.approach, stance: t.stance, result: t.result,
    dc: t.dc, total: t.total, interest: scene.interest, patience: scene.patience }, { characterId: null, campaignId: scene.campaignId });
}

/* ---- the clocks: quick taps are one change ---- */

const gathered = new Map();   // talk id -> { change, timer, speaker }
const flying = new Map();     // talk id -> { by, done }: the change that is being saved
const turning = new Set();    // the talks in which the DM is turning to somebody else

/** What is of the one who speaks, and not of the clocks. */
const isTheirs = (by) => 'feel' in by || 'suspicion' in by;

function gather(id, by, speaker = talk(id)?.speaker) {
  const g = gathered.get(id) || { change: {} };
  clearTimeout(g.timer);
  if (isTheirs(by)) g.speaker = speaker;
  for (const [k, v] of Object.entries(by)) {
    if (k === 'feel') g.change.feel = Object.fromEntries([...new Set([...Object.keys(g.change.feel || {}), ...Object.keys(v)])].map((a) => [a, (g.change.feel?.[a] || 0) + (v[a] || 0)]));
    else g.change[k] = (g.change[k] || 0) + v;
  }
  g.timer = setTimeout(() => sendGathered(id), GATHER_MS);
  gathered.set(id, g);
  paintTalks();
}

/** True when they are in, false when that is not known, null when they wait on. */
async function sendGathered(id) {
  const g = gathered.get(id);
  if (!g) return true;
  if (flying.has(id)) { g.timer = setTimeout(() => sendGathered(id), GATHER_MS); return null; }
  clearTimeout(g.timer);
  gathered.delete(id);
  const by = Object.fromEntries(Object.entries(g.change).filter(([, v]) => (typeof v === 'object' ? Object.values(v).some(Boolean) : v)));
  if (!Object.keys(by).length) { paintTalks(); return true; }
  const who = isTheirs(by) ? g.speaker : null;
  const flight = { by };
  flying.set(id, flight);
  // Tried again after the DM has turned to somebody else, a feeling would be the wrong person's.
  flight.done = change(id, `hand:${who || ''}:${JSON.stringify(by)}`, (now) => (who && now.speaker !== who ? { scene: now, refused: 'other_speaker' } : byHand(now, by, rules)),
    { tap: `talk:${id}:hand` });
  const good = await flight.done;
  flying.delete(id);
  // Turned away, for something else of the DM's hand was being saved: they wait for it.
  if (good === null) gather(id, by, who || undefined);
  paintTalks();
  return good;
}

/** Wait until no tap is left to save, neither gathered nor on its way. False when one of them was not saved. */
async function handIn(id) {
  let good = true;
  while (gathered.has(id) || flying.has(id)) {
    // eslint-disable-next-line no-await-in-loop
    if ((await (flying.get(id)?.done || sendGathered(id))) === false) good = false;
    // eslint-disable-next-line no-await-in-loop
    if (gathered.has(id)) await new Promise((go) => { setTimeout(go, 50); });
  }
  return good;
}

/** Talk to somebody else. What was tapped before is for the one who speaks now, so it goes in first. */
async function talkTo(id, who) {
  if (turning.has(id) || talk(id)?.speaker === who) return;
  turning.add(id);
  paintTalks();
  try {
    if (await handIn(id)) await change(id, `speaker:${who}`, (now) => byHand(now, { speaker: who }, rules), { tap: `talk:${id}:turn` });
  } finally { turning.delete(id); paintTalks(); }
}

/** A clock as it will be once the taps are in. */
const shownClock = (scene, name) => held(scene[name] + (flying.get(scene.id)?.by[name] || 0) + (gathered.get(scene.id)?.change[name] || 0), 0, 5);

/* ------------------------------------------------------------------ */
/* the pieces a screen is made of                                      */
/* ------------------------------------------------------------------ */

const btn = (words, onClick, { kind = 'ghost small', name = null, keep = null, off = false, pressed = null } = {}) => el('button', {
  type: 'button', class: `act ${kind}`, 'aria-label': name, 'data-keep': keep, disabled: off || null,
  'aria-pressed': pressed === null ? null : String(pressed), onClick }, words);

/** A line to write in. `on(text)` hears every letter. */
function line(keep, label, value, on, { hint = '', long = LONG, numeric = false, enter = null, tail = null } = {}) {
  const field = el('input', { type: 'text', inputmode: numeric ? 'numeric' : null, maxlength: String(long), value, placeholder: hint,
    'data-keep': `talk:${keep}`, onInput: (e) => on(e.target.value) });
  if (enter) field.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); enter(field); } });
  return el('label', { class: 'talk-line' }, el('span', { class: 'eyebrow' }, label), field, tail);
}

const pick = (keep, label, options, value, on) => el('label', { class: 'talk-line' }, el('span', { class: 'eyebrow' }, label),
  el('select', { 'data-keep': `talk:${keep}`, onChange: (e) => on(e.target.value) },
    options.map(([id, words, off]) => el('option', { value: id, selected: id === value, disabled: off || null }, words))));

const tick = (keep, words, on, set, more = null) => el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: on, 'data-keep': `talk:${keep}`,
  onChange: (e) => set(e.target.checked) }), el('span', {}, words, more ? el('small', {}, more) : null));

const fold = (keep, title, inside, open = false) => el('details', { class: 'desk-fold', open, 'data-keep': `fold:talk:${keep}`, 'data-opened': String(open) },
  el('summary', {}, title), ...inside.filter(Boolean));

const fine = (words) => el('p', { class: 'fine' }, words);

/** Ticks for the tags of an objection or a token. */
const tagTicks = (keep, tags, set) => el('div', { class: 'talk-tags', role: 'group', 'aria-label': 'What answers it' },
  Object.keys(rules.tags).map((t) => btn(t, () => set(tags.includes(t) ? tags.filter((x) => x !== t) : [...tags, t]),
    { kind: 'ghost small talk-tag', keep: `${keep}:${t}`, pressed: tags.includes(t) })));

/** "a little", nothing or "deeply": how strong a feeling is, in the words that inWords() uses. */
const strength = (n) => (Math.abs(n) <= 2 ? 'a little' : Math.abs(n) >= 5 ? 'deeply' : '');

/* ------------------------------------------------------------------ */
/* the panel                                                           */
/* ------------------------------------------------------------------ */

const view = { open: false, opening: null, form: null, ending: null, goOn: null, gates: new Set(), drafts: new Map(), edits: new Map(), tokens: new Map(), said: null, short: '' };

let alone = false;        // on a tab of its own it stands open until the DM folds it

/** The whole of it, for stage.js and the Screen. It draws itself again. */
export function socialPanel({ campaign, open = false } = {}) {
  alone = open;
  home = homeOf(campaign);
  // The Stage's own copy may be from before the last end.
  if (campaign?.id === home && !(camp?.id === home && String(camp.updatedAt || '') > String(campaign.updatedAt || ''))) camp = campaign;
  return selfPainting('data-talk', paint, { class: 'talk-host' });
}

function paint() {
  const live = liveOnes();
  if (noWords) return [el('section', { class: 'panel talk-panel' }, el('h3', {}, 'A talk'), el('p', { role: 'alert' }, noWordsWhy()))];
  if (!rules) return [];
  const late = ours().filter((s) => s.state === 'done' && s.due);
  const broken = rows.filter((s) => s._error);
  const top = [
    ...late.map(notWritten),
    live.length > 1 ? two(live) : null,
  ];
  if (live.length) return [el('section', { class: 'panel talk-panel is-on', 'aria-label': 'A talk' }, ...top.filter(Boolean), ...troubles(live[0].id), ...onNow(live[0]), ...broken.map(damaged))];
  const ready = ours().filter((s) => s.state === 'ready');
  const open = Boolean(late.length || view.form || view.opening || view.open || (alone && !view.shut));
  return [el('details', { class: 'panel desk-fold talk-panel', open, 'data-keep': 'fold:talk', 'data-opened': String(open),
    onToggle: (e) => { view.open = e.target.open; view.shut = !e.target.open; } },
    el('summary', {}, `A talk${ready.length ? ` (${ready.length} ready)` : ''}`),
    ...top.filter(Boolean),
    ...ready.map(readyRow), ...broken.map(damaged),
    view.form ? form(view.form) : el('div', { class: 'btnrow' }, btn('New talk', () => { view.form = blankForm(); paintTalks(); }, { keep: 'talk:new' })))];
}

/** What was not saved, until it is, or the DM puts it away. Its mark stays: the same press later is still the same one. */
const troubles = (id) => [...failed].filter(([, f]) => f.scene === id).map(([key, f]) => el('div', { class: 'strip is-trouble', role: 'alert' },
  el('span', { class: 'grow' }, f.words), btn('Try again', f.again, { keep: `talk:again:${id}` }),
  btn('Leave it', () => { failed.delete(key); paintTalks(); }, { name: 'Leave it: do not try that again' })));

const damaged = (s) => el('div', { class: 'desk-row' }, el('span', { class: 'grow' }, 'This talk cannot be read'),
  btn('Remove', () => remove(s, 'Remove this talk? Its file is damaged, and a daily copy may have it whole.'), { name: 'Remove the talk that cannot be read' }));

async function remove(s, ask) {
  if (!window.confirm(ask)) return;
  await oneAtATime(`talk:${s.id}`, async () => {
    try { await db.del('scenes', s.id); drop(s.id); } catch (err) { toast(err.message || NOT_SAVED, 'bad'); }
  });
  paintTalks();
}

const two = (live) => el('div', { class: 'strip is-trouble', role: 'alert' },
  el('span', { class: 'grow' }, `Two talks are on: ${listed(live.map((s) => s.title || 'no name'))}. Players see the one that opened first.`),
  btn('Put it back', () => putBack(live.at(-1)), { name: `Put back ${live.at(-1).title || 'the later one'}`, off: busy.has(live.at(-1).id) }));

const putBack = (s) => lay(s.id, 'back-to-ready', (now) => (now.state === 'live' ? { ...now, state: 'ready' } : now));

/** The end was cut off: it goes on from what the talk itself still holds. */
function notWritten(s) {
  const left = [];
  const due = s.due || {};
  if (due.people?.length) left.push(`how ${listed(due.people.map((p) => nameOf(s, p.id)))} took it`);
  if (due.faction) left.push('the standing with a faction');
  if (due.rumour) left.push('the rumour');
  if (due.secrets?.length) left.push('the secrets that were played');
  if (due.end) left.push('the line in the Story');
  const off = busy.has(s.id);
  return el('div', { class: 'strip is-trouble', role: 'alert', 'data-talk-due': s.id },
    el('span', { class: 'grow' }, el('strong', {}, `${s.title || 'A talk'}: `), 'The talk is over, but not all of it was written down.', left.length ? ` Left: ${listed(left)}.` : '',
      [...failed.values()].filter((f) => f.scene === s.id).map((f) => ` ${f.words}`)),
    btn(off ? 'Saving' : 'Try again', () => press(s.id, 'due', () => finish(talk(s.id), {})), { off }),
    btn('Leave it', () => lay(s.id, 'leave', ({ due: _, ...now }) => now), { off, name: 'Leave it: what is left will not be written' }));
}

/* ------------------------------------------------------------------ */
/* getting one ready                                                   */
/* ------------------------------------------------------------------ */

const cast = () => castOf(people.filter((p) => !p._error), { id: home });
const blankObjection = () => ({ id: `o${randomText()}`, text: '', tags: [], picked: false });
const blankForm = () => ({ made: newScene({ campaignId: home, title: '', cast: [] }), isNew: true, title: '', cast: [], after: '', objections: [blankObjection()],
  interest: 2, patience: 3, flat: false, simple: false, showInterest: false, name: '', want: '' });
const formOf = (s) => ({ made: s, isNew: false, title: s.title || '', cast: [...s.cast], after: s.after || '',
  objections: s.objections.length ? s.objections.map((o) => ({ ...o, picked: true })) : [blankObjection()],
  interest: s.interest ?? 2, patience: s.patience ?? 3, flat: s.flat === true, simple: s.simple === true, showInterest: s.showInterest === true, name: '', want: '' });

/** For the DM's one screen: a new talk with these people, its form open. False while a talk is on. */
export function readyTalkWith(cast) {
  if (liveOnes().length) return false;
  view.form = { ...blankForm(), cast: cast.slice(0, 3) };
  paintTalks();
  document.querySelector('.talk-form h4')?.focus();
  return true;
}

function form(f) {
  const set = (patch) => { Object.assign(f, patch); paintTalks(); };
  const id = f.made.id;
  const all = cast().sort((a, b) => String(a.name).localeCompare(String(b.name)));
  const left = all.filter((p) => !f.cast.includes(p.id));
  const off = busy.has(id);
  const clock = (name, words) => pick(`${id}:${name}`, words, [0, 1, 2, 3, 4, 5].map((n) => [String(n), String(n)]), String(f[name]), (v) => set({ [name]: Number(v) }));
  return el('div', { class: 'talk-form', 'data-talk-form': id },
    el('h4', { tabindex: '-1' }, f.isNew ? 'New talk' : 'Change the talk'),
    el('div', { class: 'talk-who' }, f.cast.map((p) => el('span', { class: 'chip' }, person(p)?.name || 'Somebody who is gone', ' ',
      btn('Take out', () => set({ cast: f.cast.filter((x) => x !== p) }), { name: `Take ${person(p)?.name || 'them'} out of the talk` })))),
    f.cast.length < 3 && left.length ? pick(`${id}:who`, f.cast.length ? 'And who else' : 'Who', [['', 'Pick somebody'], ...left.map((p) => [p.id, p.name || 'Unnamed'])], '',
      (v) => v && set({ cast: [...f.cast, v] })) : null,
    f.cast.length < 3 ? fold(`${id}:unknown`, 'Somebody new', [
      el('div', { class: 'talk-pair' }, line(`${id}:name`, 'Name', f.name, (v) => { f.name = v; }, { long: 80 }),
        pick(`${id}:kind`, 'What kind', Object.entries(rules.archetypes).map(([k, a]) => [k, a.name]), f.kind || 'keeper', (v) => { f.kind = v; })),
      fine('They are hidden from players until you show them.'),
      btn('Add them', () => addSomebody(f), { keep: `talk:add:${id}` })], !all.length) : null,
    line(`${id}:title`, 'What it is about', f.title, (v) => { f.title = v; }, { long: TITLE, hint: 'The toll at the bridge', tail: el('small', {}, 'Players see this while the talk is on.') }),
    fold(`${id}:more`, 'More', [
      line(`${id}:after`, 'What the party is after', f.after, (v) => { f.after = v; }, { tail: el('small', {}, 'Only you see this.') }),
      f.simple ? null : el('div', { class: 'talk-objections' }, el('span', { class: 'eyebrow' }, 'What they object to'),
        fine('Left empty, they say what somebody of their kind would. Those words come with Toon Anvil and are not sent to players. Words you write yourself are in no copy of the app.'),
        f.objections.map((o, i) => objectionField(f, o, i, set)),
        f.objections.length < 6 ? btn('Another', () => set({ objections: [...f.objections, blankObjection()] }), { name: 'Another objection' }) : null),
      f.simple ? null : el('div', { class: 'talk-pair' }, clock('interest', 'Interest to begin with'), clock('patience', 'Patience to begin with')),
      tick(`${id}:showInterest`, 'Players see how interested they are', f.showInterest, (on) => set({ showInterest: on })),
      tick(`${id}:flat`, 'The DC starts at 15, however clever they are', f.flat, (on) => set({ flat: on })),
      tick(`${id}:simple`, 'One roll decides', f.simple, (on) => set({ simple: on }))]),
    ...troubles(id),
    el('div', { class: 'btnrow' }, btn(off ? 'Saving' : f.isNew ? 'Get it ready' : 'Keep it', () => saveForm(f), { kind: 'small', off, keep: `talk:save:${id}` }),
      btn('Never mind', () => { view.form = null; paintTalks(); }, { off }),
      f.isNew ? null : btn('Remove', () => { view.form = null; remove(f.made, `Remove the talk ${f.title || 'with no name'}?`); }, { off, name: 'Remove this talk' })));
}

function objectionField(f, o, i, set) {
  const id = `${f.made.id}:o:${o.id}`;
  return el('div', { class: 'talk-objection' },
    line(id, i ? `Objection ${i + 1}` : 'They say this at once', o.text, (v) => {
      o.text = v;
      if (!o.picked) o.tags = tagsOf(null, v, rules);
    }, { hint: 'I gave my word' }),
    el('details', { class: 'desk-fold', 'data-keep': `fold:talk:${id}`, 'data-opened': 'false' }, el('summary', {}, `What answers it${o.tags.length ? `: ${o.tags.join(', ')}` : ''}`),
      tagTicks(id, o.tags, (tags) => { o.tags = tags; o.picked = true; paintTalks(); })),
    f.objections.length > 1 ? btn('Take it out', () => set({ objections: f.objections.filter((x) => x !== o) }), { name: `Take out objection ${i + 1}` }) : null);
}

async function addSomebody(f) {
  const name = clean(f.name);
  if (!name) { toast('Give them a name', 'warn'); return; }
  await oneAtATime(`talk:add:${f.made.id}`, async () => {
    try {
      const known = cast().find((p) => clean(p.name).toLowerCase() === name.toLowerCase());
      const who = known || await writePerson({ name }, { campaignId: home, shown: false, social: { archetype: f.kind || 'keeper' } });
      if (!known) people = [...people.filter((p) => p.id !== who.id), who];
      else toast(`${known.name} is there already`, 'info');
      f.cast = [...new Set([...f.cast, who.id])].slice(0, 3);
      f.name = '';
    } catch (err) { toast(err.message || NOT_SAVED, 'bad'); }
  });
  paintTalks();
}

async function saveForm(f) {
  if (!f.cast.length) { toast('Pick who it is with', 'warn'); return; }
  if (!clean(f.title)) { toast('Say what it is about', 'warn'); return; }
  // One that was put back keeps what was said and answered, as long as it says the same: other words are
  // another objection. Else the first is what they say at once.
  const same = (o) => f.made.objections.some((x) => x.id === o.id && clean(x.text) === clean(o.text));
  const objections = f.objections.filter((o) => clean(o.text)).map((o) => ({ id: o.id, text: clean(o.text), tags: o.tags,
    shown: o.shown === true && same(o), answered: o.answered === true && same(o) }));
  if (objections.length && !objections.some((o) => o.shown)) objections[0].shown = true;
  const fields = { title: clean(f.title), cast: f.cast, speaker: f.cast.includes(f.made.speaker) ? f.made.speaker : f.cast[0], after: clean(f.after), objections,
    interest: f.interest, patience: f.patience, flat: f.flat, simple: f.simple, showInterest: f.showInterest };
  const { id } = f.made;
  const good = await press(id, 'ready', async (mark) => {
    if (f.isNew) {
      const out = await db.add('scenes', { ...f.made, ...fields });
      if (out.made) return out.record;
      // The first press landed and its answer did not: what was changed since goes over it.
      take(out.record);
    }
    return changeScene(talk(id), (now) => {
      if (now.state !== 'ready') { mark.refused = 'not_ready'; return now; }
      return { ...now, ...fields };
    }, { act: mark.act });
  });
  if (good) { view.form = null; paintTalks(); }
}

const wordsFor = (s) => listed(s.cast.map((id) => nameOf(s, id)));

function readyRow(s) {
  if (view.form?.made.id === s.id) return null;
  if (view.opening === s.id) return askToOpen(s);
  return el('div', { class: 'desk-row', 'data-talk-ready': s.id }, el('span', { class: 'grow' }, el('strong', {}, s.title || 'No name'), fine(`With ${wordsFor(s) || 'nobody'}`)),
    btn('Open it', () => { view.opening = s.id; paintTalks(); }, { kind: 'small', name: `Open it: ${s.title}` }),
    btn('Change', () => { view.form = formOf(s); view.opening = null; paintTalks(); }, { name: `Change ${s.title}` }));
}

/* ---- "Open the talk?" ---- */

const personsOf = (s) => Object.fromEntries(s.cast.map((id) => [id, person(id)]).filter(([, p]) => p));

function askToOpen(s) {
  const trial = openScene(s, personsOf(s), rules);
  const who = trial.refused ? null : trial.scene.people[trial.scene.speaker];
  const rec = who && person(trial.scene.speaker);
  const say = [];
  const note = (...words) => say.push(el('li', {}, ...words));
  if (trial.refused) note(REFUSED[trial.refused]);
  for (const id of s.cast) {
    const p = person(id);
    if (p?.shown === false) {
      note(`Players can't see ${p.name} yet. On their phones it says "Someone". `, btn('Show them', () => showSomebody(p), { name: `Show ${p.name} to the players` }));
    }
  }
  if (who) {
    const level = Math.max(1, ...heroes().map((c) => Number(c.level) || 1));
    if (attitudeOf(who) === 'hostile' && !s.simple) {
      note('They are Hostile.', level < 9 && trial.scene.interest <= 2 && trial.scene.patience <= 3
        ? ' At level 1 a good talker gets a yes about 18 times in 100, and others about 6. Interest 3 or Patience 4 makes it fairer.' : '');
    }
    if (who.suspicion > 0 && !s.simple) note(`They still suspect the party${strength(who.suspicion) ? `, ${strength(who.suspicion)}` : ''}. Everything starts harder for it.`);
    if (trial.scene.objections.length > 3) note('More objections do not make somebody harder. Less patience does.');
    if (!rec.social?.int && !s.flat && JSON.stringify(rec.notes || '').includes('monsters')) note('Intelligence 10. Their stat block may say more.');
  }
  const other = liveOnes()[0];
  if (other) note(`Another talk is on: ${other.title}. End that one first.`);
  const due = ours().find((x) => x.state === 'done' && x.due);
  if (due) note(`The last talk is not all written down: ${due.title}. Try that again first, or leave it.`);
  const off = busy.has(s.id);
  return el('div', { class: 'talk-ask', 'data-talk-ask': s.id }, el('h4', { tabindex: '-1' }, 'Open the talk?'),
    el('p', {}, el('strong', {}, s.title), `, with ${wordsFor(s) || 'nobody'}.`), say.length ? el('ul', { class: 'talk-notes' }, say) : null,
    ...troubles(s.id),
    el('div', { class: 'btnrow' }, btn(off ? 'Saving' : 'Open it', () => openIt(s), { kind: 'small', keep: `talk:open:${s.id}`, off: off || Boolean(trial.refused || other || due) }),
      btn('Not yet', () => { view.opening = null; paintTalks(); }, { off })));
}

async function showSomebody(p) {
  try { const saved = await setShown(p, true); people = people.map((x) => (x.id === saved.id ? saved : x)); toast(`Players can see ${p.name}`, 'ok'); } catch (err) { toast(err.message || NOT_SAVED, 'bad'); }
  paintTalks();
}

async function openIt(s) {
  if (await press(s.id, 'open', (mark) => goLive(talk(s.id), { act: mark.act, rules }))) { view.opening = null; view.goOn = s.id; paintTalks(); }
}

/* ------------------------------------------------------------------ */
/* while it is on                                                      */
/* ------------------------------------------------------------------ */

const lastTurn = (scene) => scene.turns.filter((t) => t.replies).at(-1) || null;

function onNow(scene) {
  if (view.ending?.id === scene.id) return [endCard(scene)];
  const now = sessionNow();
  // An evening has its id only from the first line in its Story: before that, the hour says it.
  const old = view.goOn !== scene.id && (scene.sessionId ? (now || session.isOpen()) && scene.sessionId !== now
    : Date.now() - Date.parse(scene.liveAt || '') > LAST_TIME_MS);
  const wait = waitingFor(scene);
  return [
    old ? stillOpen(scene, now) : null,
    ...gateNotes(scene),
    head(scene), whatNow(scene), theySay(scene),
    ...wait.map((m) => (m.move.approach === 'prepare' ? preparedCard(scene, m) : moveCard(scene, m))),
    ...usedOn(scene),
    fold(`${scene.id}:table`, 'Somebody at the table', atTable(scene), true),
    byTheHand(scene),
    fold(`${scene.id}:who`, 'Who they are', whoTheyAre(scene)),
    scene.simple ? null : fold(`${scene.id}:shown`, `What was shown${scene.facts.length ? ` (${scene.facts.length})` : ''}`, wasShown(scene)),
    fold(`${scene.id}:turns`, `Turn by turn${scene.turns.length ? ` (${scene.turns.length})` : ''}`, turnByTurn(scene)),
    isOver(scene) ? null : el('div', { class: 'btnrow' }, btn('End the talk', () => startEnd(scene), { keep: `talk:end:${scene.id}` })),
  ].filter(Boolean);
}

const stillOpen = (scene, now) => el('div', { class: 'strip', role: 'status' }, el('span', { class: 'grow' }, 'This talk is still open since last time.'),
  btn('Go on', () => { view.goOn = scene.id; lay(scene.id, 'go-on', (s) => ({ ...s, sessionId: now })); }),
  btn('End it', () => startEnd(scene), { name: 'End the talk from last time' }), btn('Put it back', () => putBack(scene), { off: busy.has(scene.id) }));

const AXIS = { trust: ['Trust', 'Distrust'], respect: ['Respect', 'Scorn'], fear: ['Fear', 'Boldness'], affection: ['Affection', 'Coldness'], suspicion: ['Suspicion', 'Suspicion'] };
const gateNotes = (scene) => scene.cast.flatMap((id) => (scene.people[id]?.gates || []).filter((g) => g.open && !view.gates.has(`${scene.id}:${id}:${g.id}`))
  .map((g) => el('div', { class: 'strip talk-gate', role: 'status' },
    el('span', { class: 'grow' }, el('strong', {}, `${nameOf(scene, id)}: `), `${(AXIS[g.axis] || ['It'])[g.at < 0 ? 1 : 0]} is high enough: ${g.text}.`),
    btn('Seen', () => { view.gates.add(`${scene.id}:${id}:${g.id}`); paintTalks(); }, { name: `Seen: ${g.text}` }))));

function head(scene) {
  const turns = scene.turns.filter((t) => t.replies);
  const [was, now] = [turns.at(-2)?.replies, turns.at(-1)?.replies];
  const interest = shownClock(scene, 'interest');
  const patience = shownClock(scene, 'patience');
  return el('div', { class: 'talk-head' }, el('h3', { tabindex: '-1', 'data-keep': 'talk:head' }, scene.title || 'A talk'),
    scene.cast.length > 1 ? el('div', { class: 'talk-who', role: 'group', 'aria-label': 'Who is being talked to' }, scene.cast.map((id) => btn(
      [`Talk to ${nameOf(scene, id)}`, was?.[id] && now?.[id] && was[id].move !== now[id].move ? el('small', {}, 'Thinks again') : null],
      () => talkTo(scene.id, id), { pressed: id === scene.speaker })))
      : el('p', {}, 'With ', el('strong', {}, nameOf(scene, scene.speaker))),
    scene.simple ? fine('One roll decides this one.') : el('p', { class: 'talk-clocks' }, el('strong', { 'data-talk-interest': interest }, `Interest ${interest} of 5`),
      el('strong', { 'data-talk-patience': patience }, `Patience ${patience} of 5`), ` ${bandOf(patience, rules).name.toLowerCase()}`));
}

/** What the one who speaks does now: { key, mine, turn }. */
function cueOf(scene) {
  const t = lastTurn(scene);
  const key = `${scene.id}:${t?.n || 0}:${scene.speaker}`;
  return { key, turn: t, mine: view.said?.key === key ? view.said : t?.replies?.[scene.speaker] || null };
}

/** For the helper (helper-offers.js): that line, what a model is asked to say it another way, and where the answer goes. Null when there is none. */
export function cueNow() {
  const [scene] = liveOnes();
  if (!scene || !rules || isOver(scene)) return null;
  const { key, mine } = cueOf(scene);
  return mine ? { name: nameOf(scene, scene.speaker), ask: cueAsk(scene, scene.speaker, mine.cue, rules), at: { key, move: mine.move } } : null;
}
/** Put these words in its place. False when the talk has gone on since. */
export async function keepCue(at, text) {
  const [scene] = liveOnes();
  const cue = cueKept(text);
  if (!scene || !cue || cueOf(scene).key !== at.key) return false;
  const { turn } = cueOf(scene);
  if (turn) { await keepReply(scene, turn.n, scene.speaker, { move: at.move, cue }); return true; }
  view.said = { key: at.key, move: at.move, cue };
  paintTalks();
  return true;
}

/** The talk that is on with that person now, or null. One of a single roll has no Interest to move. */
export const talkOn = (id) => liveOnes().find((s) => s.speaker === id && !s.simple && !isOver(s)) || null;
/** For the helper, after a session: their Interest one step up or down, as the press beside it does. */
export async function moveInterest(id, by) {
  const scene = talkOn(id);
  if (!scene || !rules) throw new Error('That talk is over.');
  gather(scene.id, { interest: by });
  if (!await handIn(scene.id)) throw new Error('That was not saved.');
}

/** The line to play them by, how they feel, and what else they might do. */
function whatNow(scene) {
  if (isOver(scene)) {
    return el('div', { class: 'talk-over', role: 'status' }, el('strong', {}, scene.interest >= 5 ? 'They have decided.' : scene.simple && scene.interest >= 4 ? 'They have decided.' : 'They have had enough.'),
      btn('End the talk', () => startEnd(scene), { kind: 'small', keep: `talk:end:${scene.id}` }));
  }
  const id = scene.speaker;
  const t = lastTurn(scene);
  const now = t?.replies?.[id] || null;
  const seed = `${scene.id}:${t?.n || 0}:${id}`;
  const ranked = rankReplies(scene, id, seed, rules).map((r) => r.move);
  const mine = view.said?.key === seed ? view.said : now;
  const might = [...new Set([mine?.move, ...ranked].filter(Boolean))].slice(0, 3);
  const feel = inWords(scene.people[id]);
  const play = (move) => {
    const cue = cueFor(scene, id, move, seed, rules);
    if (!t) { view.said = { key: seed, move, cue }; paintTalks(); return; }
    keepReply(scene, t.n, id, { move, cue });
  };
  return el('div', { class: 'talk-now' },
    mine ? el('p', { class: 'talk-cue', 'data-talk-cue': '' }, mine.cue) : null,
    el('p', { class: 'talk-feel' }, `${feel.mood}. ${feel.text ?? ''}`),
    el('div', { class: 'btnrow talk-might' }, el('span', { class: 'eyebrow' }, 'They might'),
      might.map((m) => btn(rules.moves[m].name, () => play(m), { pressed: m === mine?.move }))),
    mine && local ? anotherWay(scene, t, id, mine) : null);
}

const keepReply = (scene, n, npc, reply) => lay(scene.id, `reply:${n}:${npc}:${reply.cue}`, (now) => ({ ...now, turns: now.turns.map((t) => (t.n === n && t.replies
  ? { ...t, replies: { ...t.replies, [npc]: reply } } : t)) }), { tap: `talk:${scene.id}:hand` });

function anotherWay(scene, t, npc, mine) {
  const key = `${scene.id}:${t?.n || 0}:${npc}`;
  const other = view.other?.key === key ? view.other : null;
  return el('div', { class: 'talk-other' },
    other?.text != null ? [line(`other:${key}`, 'Another way to say it', other.text, (v) => { other.text = v; }, { long: 300 }),
      btn('Keep', () => {
        const cue = cueKept(other.text);
        view.other = null;
        if (!cue) { paintTalks(); return; }
        if (t) keepReply(scene, t.n, npc, { move: mine.move, cue }); else { view.said = { key, move: mine.move, cue }; paintTalks(); }
      }, { name: 'Keep these words' }),
      other.cut ? fine('It stopped in the middle. Change it, or ask again.') : null] : null,
    btn(other?.busy ? 'Writing' : 'Say it another way', async () => {
      view.other = { key, busy: true };
      paintTalks();
      const { maxTokens, system, prompt } = cueAsk(scene, npc, mine.cue, rules);
      const goes = along(camp, 'social_cue', { person: nameOf(scene, npc), texts: await textsOfBook(camp).catch(() => []) }, false);
      const r = await onTerms('social_cue', (agreed, deal) => generateText({ agreed, capability: 'social_cue', maxTokens, system: goes.system(system, prompt), samples: goes.samples(deal, prompt), prompt }))
        .catch(() => ({ ok: false }));
      if (view.other?.key !== key) return;
      const copied = r.ok ? goes.wrong(r.text, mine.cue) : '';
      const text = r.ok && !copied ? cueKept(r.text) : '';
      view.other = text ? { key, text, cut: r.cut === true || cueTooLong(r.text) } : null;
      if (!text) toast(copied || r.reason || 'It wrote nothing. Try again.', 'warn');
      paintTalks();
    }, { off: other?.busy }));
}

function theySay(scene) {
  if (scene.simple) return null;
  const row = (o) => el('li', { class: o.answered ? 'is-answered' : null }, el('span', { class: 'grow' }, el('b', {}, `${scene.objections.indexOf(o) + 1}. `),
    o.answered ? el('s', {}, o.text) : o.text, o.answered ? ' ' : null, o.answered ? el('span', { class: 'chip ok' }, 'Answered') : null),
  o.answered ? null : btn('Answered', () => objection(scene, { answer: o.id }), { name: `Answered: ${o.text}` }),
  o.answered || o.shown ? null : btn('Say it now', () => objection(scene, { say: o.id }), { name: `Say it now: ${o.text}` }));
  const out = scene.objections.filter((o) => o.shown || o.answered);
  const back = hidden(scene);
  return el('div', { class: 'talk-said' }, el('span', { class: 'eyebrow' }, 'What they said'),
    el('ol', {}, out.map(row)), back.length ? [el('span', { class: 'eyebrow' }, 'Not said yet. Only you see these.'), el('ol', { class: 'is-held' }, back.map(row))] : null);
}
const objection = (scene, by) => change(scene.id, `hand:${JSON.stringify(by)}`, (now) => byHand(now, by, rules), { tap: `talk:${scene.id}:hand` });

/* ------------------------------------------------------------------ */
/* what a move comes to                                                */
/* ------------------------------------------------------------------ */

const PART = { guarded: 'for a guarded Probe', objection: 'for what they said', motivation: 'for what moves them', stumbled: 'for what moves them, though nobody knew it',
  pitfall: 'for what puts them off', token: 'for what is played with it' };

/** "DC 13: 16 for how clever they are, 2 more for what they said, 5 less for what moves them." Suspicion never as a number. */
function dcWords(seen) {
  const parts = seen.parts.filter((p) => p.why !== 'suspicion').map((p) => `${Math.abs(p.by)} ${p.by > 0 ? 'more' : 'less'} ${PART[p.why] || ''}`.trim());
  return `DC ${seen.dc}: ${[seen.base > 15 ? `${seen.base} for how clever they are` : '15 to begin with', ...parts].join(', ')}${
    seen.parts.some((p) => p.why === 'suspicion') ? ', and more, because they suspect you' : ''}.`;
}

/** "Interest +1, Patience -1. It answers "I gave my word"." */
function onWords(scene, on) {
  const say = (id) => (scene.objections.find((o) => o.id === id)?.text || '').replace(/\.$/, '');
  const clocks = [on.interest ? `Interest ${sign(on.interest)}` : '', on.patience ? `Patience ${sign(on.patience)}` : ''].filter(Boolean).join(', ');
  return [clocks ? `${clocks}.` : 'No clock moves.', on.answers ? `It answers "${say(on.answers)}".` : '', on.says ? `Then they say "${say(on.says)}".` : '',
    on.suspicion ? 'They will suspect you more.' : ''].filter(Boolean).join(' ');
}

/** What lies on the roll, by name, and which dice are thrown for it. */
function leanWords(scene, move, seen, added = null) {
  const mood = move.attitude || attitudeOf(scene.people[scene.speaker]);
  const up = [...(move.lean?.up || []), move.help ? 'Help' : '', mood === 'friendly' ? 'they are Friendly' : ''].filter(Boolean);
  const down = [...(move.lean?.down || []), mood === 'hostile' ? 'they are Hostile' : ''].filter(Boolean);
  const out = [added?.n ? `${sign(added.n)} from ${added.from || 'dice of their own'}.` : '', up.length ? `Advantage: ${up.join(', ')}.` : '', down.length ? `Disadvantage: ${down.join(', ')}.` : ''];
  if (up.length && down.length) out.push('So one die.');
  else if (seen.mode === 'advantage') out.push('So the better of two dice.');
  else if (seen.mode === 'disadvantage') out.push('So the worse of two dice.');
  return out.filter(Boolean).join(' ');
}

/** The ticks for this hero and this talk. A step back undoes none of them. */
function leanTicks(scene, heroId, names = []) {
  const own = scene.leans?.[heroId] || {};
  const who = heroName(heroId);
  const charmed = `Charmed by ${who}`;
  const set = (patch) => lay(scene.id, `lean:${heroId}:${JSON.stringify(patch)}`, (now) => ({ ...now,
    leans: { ...now.leans, [heroId]: { up: [], down: [], off: [], attitude: null, ...now.leans?.[heroId], ...patch } } }), { tap: `talk:${scene.id}:lean` });
  const off = own.off || [];
  return el('div', { class: 'talk-leans' },
    tick(`${scene.id}:${heroId}:charmed`, charmed, Boolean(own.up?.includes(charmed)), (on) => set({ up: on ? [charmed] : [] })),
    pick(`${scene.id}:${heroId}:mood`, `To ${who} they are`, MOODS, own.attitude || '', (v) => set({ attitude: v || null })),
    own.attitude || own.up?.length ? fine('When a charm ends, they know. What they make of it is yours to say.') : null,
    [...new Set([...names, ...off])].map((n) => tick(`${scene.id}:${heroId}:off:${n}`, `Not ${n} for this`, off.includes(n), (on) => set({ off: on ? [...off, n] : off.filter((x) => x !== n) }))));
}

/** A token as the engine takes it: with its tags, and what the DM says it answers. */
function tokenFor(scene, token, fits) {
  if (!token?.text) return null;
  const known = scene.tokens.find((t) => t.id === token.id);
  return { id: token.id || `tok-${randomText()}`, kind: token.kind, text: token.text, tags: known?.tags || token.tags || tagsOf(token.kind, token.text, rules),
    ...(fits === undefined ? {} : { answers: fits || false }) };
}

/** "Fits: 'And who pays?'" with a picker to say otherwise. */
function fitPicker(scene, keep, token, fits, set) {
  const open = standing(scene);
  const auto = open.find((o) => o.tags.some((t) => token.tags.includes(t)));
  const now = fits === undefined ? auto?.id || '' : fits || '';
  return el('div', { class: 'talk-fits' }, el('p', {}, `${rules.tokens[token.kind]?.name || 'Token'}: `, el('strong', {}, token.text)),
    pick(`${keep}:fits`, 'Fits', [['', 'Nothing they have said'], ...open.map((o) => [o.id, o.text])], now, (v) => set(v)),
    now && scene.interest >= 3 ? fine('It answers that. It takes them no further: somebody still has to ask.') : null);
}

/** Play one turn on the talk as it is stored, once whatever is lost. */
const turnOn = (id, move, dice, what) => async (mark) => {
  let done = null;
  mark.refused = null;
  const scene = await changeScene(talk(id), (now) => {
    const by = moveFor(now, move);
    // "No roll: it works" is true of the DC as it is now, and not as it was when the button was drawn.
    const counts = dice.works === undefined ? dice : { total: preview(now, by, rules).dc - (dice.works ? 0 : 1) };
    const out = playTurn(now, by, counts, rules);
    mark.refused = out.refused;
    done = out.refused ? null : out;
    return out.refused ? now : out.scene;
  }, { act: mark.act });
  if (done) { tellTurn(scene, done.scene.turns.at(-1)); sayResult(done, what); }
  return scene;
};
const sayResult = (out, who) => toast(out.result === 'token' ? `${who}: it answers that.` : `${who}: ${out.total} against DC ${out.dc}, ${RESULTS[out.result]}.`, out.result?.startsWith('lost') ? 'warn' : 'ok');

/* ---- a move from a phone ---- */

/** The lines that wait, the oldest first: { line, move }, the move with its id and its hero. */
function waitingFor(scene) {
  return waiting(moves, scene).map((x) => ({ line: x, move: { ...(x.payload || x), id: x.id, heroId: x.payload ? x.characterId : x.heroId } }));
}

/**
 * The features used in this talk that the DM has not answered: what it is, the saving throw it asks for, and what
 * comes of it. "It works" lays the charm on the one they talk to; the phone is told nothing by it.
 */
function usedOn(scene) {
  const heard = new Set(scene.heard.map((h) => h.id));
  return used.filter((e) => e.payload.talk === scene.id && e.id && !heard.has(e.id)).map((e) => {
    const { spell, result, ask, asks, puts = [] } = e.payload;
    const who = heroName(e.characterId);
    const name = String(spell || 'a feature').slice(0, 60);
    const charms = Array.isArray(puts) && puts.includes('charmed');
    const seen = (now) => ({ ...now, heard: [...now.heard, { id: e.id, heroId: e.characterId, what: 'passed', throw: null }] });
    const done = (works) => lay(scene.id, `used:${e.id}:${works}`, (now) => {
      const own = now.leans?.[e.characterId];
      return seen(works && charms ? { ...now, leans: { ...now.leans, [e.characterId]: { down: [], off: [], attitude: null, ...own, up: [...new Set([...(own?.up || []), `Charmed by ${who}`])] } } } : now);
    }, { tap: `talk:${e.id}` });
    const saving = busy.has(scene.id);
    return el('div', { class: 'talk-move', 'data-talk-used': e.id, role: 'status' },
      el('p', { class: 'talk-from' }, el('strong', {}, who), ` used ${name}.`),
      ask?.save ? el('p', {}, `${nameOf(scene, scene.speaker)} makes a ${ask.save.toUpperCase()} save, DC ${ask.dc}.`)
        : asks ? el('p', {}, `${nameOf(scene, scene.speaker)} makes a ${String(asks).slice(0, 3).toUpperCase()} save. Its words give no number: 8, the hero's Proficiency Bonus and the ability they cast with is usual.`) : null,
      result && result !== 'used' ? fine(`Rolled: ${result}.`) : null,
      charms ? fine('When it works they are Charmed: the hero has Advantage to talk to them. When a charm ends, they know.') : null,
      el('div', { class: 'btnrow' }, btn(ask?.save || asks ? 'The save failed: it works' : 'It works', () => done(true), { kind: 'small', keep: `talk:used:${e.id}`, name: `It works: ${name}, used by ${who}`, off: saving }),
        btn(ask?.save || asks ? 'They saved' : 'It does nothing', () => done(false), { name: `It does nothing: ${name}, used by ${who}`, off: saving })));
  });
}

function moveCard(scene, { line: sent, move: raw }) {
  const { id } = raw;
  const edit = view.edits.get(id) || {};
  // On what is there by now: a total may have been typed since this was drawn.
  const set = (patch) => { view.edits.set(id, { ...view.edits.get(id), ...patch }); paintTalks(); };
  const who = heroName(raw.heroId);
  const approach = edit.approach || raw.approach;
  // What is spent by now would shut the DM out of the roll: so it can be left out. The dice stay as they fell.
  const asked = { ...raw, help: raw.help === true && !edit.noHelp, token: edit.noToken ? null : raw.token };
  const token = approach === 'probe' ? null : tokenFor(scene, asked.token, edit.fits);
  const move = moveFor(scene, { ...asked, approach, stance: edit.stance || raw.stance, find: approach === 'probe' ? edit.find || raw.find || 'motivation' : null, token });
  /** The roll as it counts now: the total the DM typed, or what the phone sent. Null for a total that is none. */
  const rollNow = () => {
    const typed = clean(view.edits.get(id)?.total);
    const total = typed ? Number(typed) : raw.total ?? null;
    if (total === null) return { dice: raw.dice, skill: raw.bonus || 0, added: raw.added || 0 };
    return !typed || isTotal(total) ? { total } : null;
  };
  const seen = preview(scene, move, rules);
  const comesTo = el('div', {});
  /** What it comes to, said again for each letter of another total. The field itself is not drawn anew. */
  const sayWhat = () => {
    const dice = seen.refused ? null : rollNow();
    const out = dice && playTurn(scene, move, dice, rules);
    comesTo.replaceChildren(...(out && !out.refused ? [el('p', { class: 'talk-result', 'data-talk-result': out.result },
      el('strong', {}, out.result === 'token' ? 'No roll needed.' : `That is ${out.total}: ${RESULTS[out.result]}.`), ' ',
      onWords(scene, out.result === 'token' ? seen.on.token : seen.on[out.result]))] : []));
  };
  sayWhat();
  const saving = busy.has(scene.id);
  const way = rules.approaches[approach]?.name.toLowerCase() || 'something';
  const use = async () => {
    const counts = rollNow();
    if (!counts) { toast(REFUSED.dice, 'warn'); return; }
    if (gathered.has(scene.id)) await sendGathered(scene.id);
    await press(scene.id, `use:${id}`, async (mark) => {
      let done = null;
      mark.refused = null;
      const got = await useMove(talk(scene.id), sent, (now) => {
        const step = playTurn(now, { ...moveFor(now, { ...asked, approach: move.approach, stance: move.stance, find: move.find, token }), id }, counts, rules);
        mark.refused = step.refused;
        done = step.refused ? null : step;
        return step.refused ? now : step.scene;
      }, { act: mark.act });
      const stored = got && 'scene' in got ? got.scene : got;
      if (done && !got?.refused) { view.edits.delete(id); tellTurn(stored, done.scene.turns.at(-1)); sayResult(done, who); }
      if (got?.refused) lookAgain(got);
      return got;
    }, { tap: `talk:${id}` });
  };
  return el('div', { class: 'talk-move', 'data-talk-move': id, role: 'status' },
    el('p', { class: 'talk-from' }, el('strong', {}, who), ` ${approach === 'evidence' ? 'presents evidence' : `goes by: ${way}`}, ${(rules.stances[move.stance]?.name || '').toLowerCase()}`,
      approach === 'probe' ? `, after ${(FINDS.find(([f]) => f === move.find)?.[1] || '').toLowerCase()}` : '', '. ',
      raw.total !== null && raw.total !== undefined ? `${raw.total}, with real dice.` : raw.dice ? `${dieWords(raw, seen)}, ${sign(raw.bonus || 0)} ${raw.skill || ''}.` : ''),
    raw.say ? el('p', { class: 'talk-words' }, `"${raw.say}"`) : null,
    raw.claim ? fine(`What is not so: "${raw.claim}"`) : null,
    token ? fitPicker(scene, id, token, edit.fits, (v) => set({ fits: v })) : null,
    seen.refused ? el('p', { class: 'talk-no' }, REFUSED[seen.refused]) : seen.dc === null ? null : el('p', { class: 'fine' }, dcWords(seen)),
    comesTo,
    seen.refused || seen.dc === null ? null : el('p', { class: 'fine' }, leanWords(scene, move, seen, raw.added ? { n: raw.added, from: raw.from } : null)),
    el('div', { class: 'btnrow' }, btn(saving ? 'Saving' : 'Use it', use, { kind: 'small', keep: `talk:use:${id}`, name: `Use it: ${who}`, off: saving || Boolean(seen.refused) }),
      btn('Put aside', () => press(scene.id, `pass:${id}`, (mark) => passMove(talk(scene.id), sent, { act: mark.act }), { tap: `talk:${id}` }), { name: `Put aside: ${who}`, off: saving })),
    fold(`${id}:change`, 'Change it first', [
      el('div', { class: 'talk-pair' },
        pick(`${id}:approach`, 'The way', Object.entries(rules.approaches).filter(([a]) => !(scene.simple && a === 'probe')).map(([a, w]) => [a, w.name]), approach, (v) => set({ approach: v })),
        scene.simple ? null : pick(`${id}:stance`, 'The manner', Object.entries(rules.stances).map(([s, w]) => [s, w.name]), move.stance, (v) => set({ stance: v }))),
      approach === 'probe' ? pick(`${id}:find`, 'After what', FINDS, move.find, (v) => set({ find: v })) : null,
      raw.help ? tick(`${id}:noHelp`, 'Without the help', Boolean(edit.noHelp), (on) => set({ noHelp: on })) : null,
      raw.token?.text && approach !== 'probe' && !scene.simple ? tick(`${id}:noToken`, 'Without what is played', Boolean(edit.noToken), (on) => set({ noToken: on }), raw.token.text) : null,
      line(`${id}:total`, 'Another total', edit.total || '', (v) => {
        view.edits.set(id, { ...view.edits.get(id), total: v });
        sayWhat();
      }, { numeric: true, long: 4 }),
      leanTicks(scene, raw.heroId, [...(raw.lean?.up || []), ...(raw.lean?.down || [])])]));
}

/** The store found a newer move of that hero, or none: read what waits once more. */
function lookAgain(got) { if (['newer', 'used'].includes(got.refused)) logOf(['social_move']).then((all) => { moves = all; paintTalks(); }, () => {}); }

const dieWords = (m, seen) => (seen.mode === 'advantage' || seen.mode === 'disadvantage' ? `${m.dice[0]} and ${m.dice[1]} on the dice` : `${m.dice[0]} on the die`);

function preparedCard(scene, { line: sent, move }) {
  const who = heroName(move.heroId);
  const edit = view.edits.get(move.id) || {};
  const text = clean(move.token?.text || move.say);
  const tags = edit.tags || tagsOf('prep', text, rules);
  const seat = (session.current()?.profiles || []).find((p) => (p.characterIds || []).includes(move.heroId))?.characterIds || [move.heroId];
  const saving = busy.has(scene.id);
  const allow = () => press(scene.id, `use:${move.id}`, (mark) => useMove(talk(scene.id), sent, (now) => ({ ...now,
    tokens: [...now.tokens, { id: `tok-${mark.act}`, heroId: move.heroId, kind: 'prep', text, tags, sessionId: sessionNow() }] }), { act: mark.act }), { tap: `talk:${move.id}` });
  return el('div', { class: 'talk-move', 'data-talk-move': move.id, role: 'status' }, el('p', {}, el('strong', {}, who), ` prepared something: "${text}"`),
    mayPrepare(ours(), seat, sessionNow()) ? null : fine(`${who} has prepared something this session already.`),
    fold(`${move.id}:tags`, `What it answers${tags.length ? `: ${tags.join(', ')}` : ''}`, [tagTicks(move.id, tags, (t) => { view.edits.set(move.id, { ...edit, tags: t }); paintTalks(); })]),
    el('div', { class: 'btnrow' }, btn(saving ? 'Saving' : 'Allow it', allow, { kind: 'small', name: `Allow it: ${who}`, off: saving }),
      btn('Put aside', () => press(scene.id, `pass:${move.id}`, (mark) => passMove(talk(scene.id), sent, { act: mark.act }), { tap: `talk:${move.id}` }), { name: `Put aside: ${who}`, off: saving })));
}

/* ---- somebody at the table ---- */

function draftFor(scene) {
  if (!view.drafts.has(scene.id)) view.drafts.set(scene.id, { hero: '', approach: 'appeal', stance: 'sincere', find: 'motivation', skill: '', help: false, claim: '', token: null, fits: undefined, total: '', giveText: '', giveKind: 'evidence' });
  const d = view.drafts.get(scene.id);
  if (!heroes().some((c) => c.id === d.hero)) d.hero = getState().characterId && heroes().some((c) => c.id === getState().characterId) ? getState().characterId : heroes()[0]?.id || '';
  if (d.help && scene.helped) d.help = false;
  if (d.token && scene.turns.some((t) => t.token?.id === d.token.id)) { d.token = null; d.fits = undefined; }
  return d;
}

const ownOf = (d) => {
  const hero = heroes().find((c) => c.id === d.hero);
  if (!hero) return null;
  const sheet = derive(hero, sources());
  const all = rules.approaches[d.approach].skills;
  const skill = all.includes(d.skill) ? d.skill : [...all].sort((a, b) => ownRoll(sheet, b).mod - ownRoll(sheet, a).mod)[0];
  // What costs something is spent by the hero's own player, on their screen or their sheet.
  const helps = talkHelps(sheet, skill, ownRoll(sheet, skill)).filter((h) => !h.pays).map((h) => ({ ...h, picked: d.helps?.[h.id] ?? h.on }));
  return { skill, all: all.map((s) => ({ skill: s, ...ownRoll(sheet, s) })), helps, ...withHelps(ownRoll(sheet, skill), helps.filter((h) => h.picked)) };
};

function moveOf(scene, d, own = null) {
  const probe = d.approach === 'probe';
  return moveFor(scene, { id: null, heroId: d.hero || null, approach: d.approach, stance: scene.simple ? 'sincere' : d.stance, find: probe ? d.find : null,
    token: probe || scene.simple ? null : tokenFor(scene, d.token, d.fits), help: d.help, claim: d.approach === 'deceive' ? clean(d.claim) || null : null,
    lean: own ? { up: own.up || [], down: own.down || [] } : null });
}

function atTable(scene) {
  const d = draftFor(scene);
  const set = (patch) => { Object.assign(d, patch); paintTalks(); };
  const key = scene.id;
  const all = heroes();
  const own = ownOf(d);
  const move = moveOf(scene, d, own);
  const seen = preview(scene, move, rules);
  const saving = busy.has(scene.id);
  const spent = new Set(scene.turns.map((t) => t.token?.id).filter(Boolean));
  const ways = Object.entries(rules.approaches).filter(([a]) => !(scene.simple && a === 'probe')).map(([a, w]) => {
    const p = preview(scene, { ...moveOf(scene, { ...d, approach: a }, null), token: null }, rules);
    const cost = p.refused ? REFUSED[p.refused] : `DC ${p.dc}. Failing: ${onWords(scene, { ...p.on.lost, says: null }).replace(/\.$/, '')}`;
    return el('button', { type: 'button', class: 'talk-pick', 'aria-pressed': String(d.approach === a), 'data-keep': `talk:way:${a}`, onClick: () => set({ approach: a, skill: '' }) },
      el('strong', {}, w.name), el('small', {}, cost));
  });
  const free = seen.on?.token;
  return [
    all.length ? pick(`${key}:hero`, 'Who speaks', all.map((c) => [c.id, c.name || 'Unnamed']), d.hero, (v) => set({ hero: v, skill: '', token: null, fits: undefined })) : fine('There is no hero yet. You can still type a total.'),
    el('div', { class: 'talk-ways', role: 'group', 'aria-label': 'How they go about it' }, ways),
    d.approach === 'probe' ? pick(`${key}:find`, 'After what', FINDS, d.find, (v) => set({ find: v })) : null,
    d.approach === 'deceive' && !scene.simple ? line(`${key}:claim`, 'What they claim', d.claim, (v) => { d.claim = v; }, { hint: 'The thing that is not so' }) : null,
    scene.simple ? null : el('div', { class: 'talk-row', role: 'group', 'aria-label': 'The manner' }, Object.entries(rules.stances).map(([s, w]) => btn(w.name, () => set({ stance: s }), { pressed: d.stance === s, keep: `talk:stance:${s}` }))),
    d.token && move.token ? el('div', {}, fitPicker(scene, key, move.token, d.fits, (v) => set({ fits: v })), btn('Play something else', () => set({ token: null, fits: undefined }))) : null,
    scene.helped ? null : tick(`${key}:help`, 'Somebody helps', d.help, (on) => set({ help: on }), 'Once in a talk'),
    seen.refused ? el('p', { class: 'talk-no' }, REFUSED[seen.refused]) : free ? el('p', {}, 'No roll needed. ', onWords(scene, free))
      : el('p', { class: 'fine' }, dcWords(seen), ' ', leanWords(scene, move, seen)),
    seen.refused || free || !own ? null : own.all.length > 1 ? pick(`${key}:skill`, 'Skill', own.all.map((s) => [s.skill, `${cap(s.skill)} ${sign(s.mod)}`]), own.skill, (v) => set({ skill: v })) : fine(`${cap(own.skill)} ${sign(own.mod)}`),
    seen.refused || free ? null : (own?.helps || []).map((h) => tick(`${key}:helps:${h.id}`, `${h.name}: ${h.says}`, h.picked, (on) => set({ helps: { ...d.helps, [h.id]: on } }), h.only || '')),
    seen.refused ? null : free ? el('div', { class: 'btnrow' }, btn(saving ? 'Saving' : 'Play it', () => tableTurn(scene, {}), { kind: 'small', off: saving }))
      : el('div', { class: 'btnrow talk-go' }, own ? btn(saving ? 'Saving' : 'Roll', () => tableTurn(scene, null), { kind: 'small', off: saving, keep: `talk:roll:${key}` }) : null,
        line(`${key}:total`, 'Or a total', d.total, (v) => { d.total = v; }, { numeric: true, long: 4, enter: () => typedTurn(scene) }),
        btn('Use the total', () => typedTurn(scene), { off: saving }),
        btn('No roll: it works', () => tableTurn(scene, { works: true }), { off: saving }), btn('No roll: it does not', () => tableTurn(scene, { works: false }), { off: saving })),
    scene.simple || d.approach === 'probe' || !all.length ? null : fold(`${key}:hand`, 'Play something', hand(scene, d, spent, set)),
    d.hero ? fold(`${key}:leans`, `What lies on ${heroName(d.hero)}`, [leanTicks(scene, d.hero, [...(own?.up || []), ...(own?.down || [])])]) : null,
  ];
}

function typedTurn(scene) {
  const text = clean(draftFor(scene).total);
  const n = Number(text);
  if (!text || !isTotal(n)) { toast('Type what the dice came to, bonus and all', 'warn'); return; }
  tableTurn(scene, { total: n });
}

/** `dice` null: the app throws them. They stay with the press until it is in. */
async function tableTurn(scene, dice, patch = {}) {
  const tap = `talk:${scene.id}:turn`;
  if (secondTap(tap)) return;
  if (gathered.has(scene.id)) await sendGathered(scene.id);
  const d = { ...draftFor(scene), ...patch };
  const own = ownOf(d);
  const move = moveOf(scene, d, own);
  const what = `turn:${JSON.stringify([d.hero, d.approach, d.stance, d.find, d.skill, d.help, d.claim, d.token?.id, d.fits, d.helps, dice])}`;
  const rng = cryptoRng('talk');
  const fell = marks.get(`${scene.id}|${what}`)?.fell || dice || { dice: lift([rng.die(20), rng.die(20)], own), skill: own?.mod || 0,
    added: (own?.dice || []).reduce((sum, x) => sum + (x.less ? -1 : 1) * roll(x.dice, { rng }).total, 0) + (own?.extra || []).reduce((sum, x) => sum + x.n, 0) };
  const good = await press(scene.id, what, turnOn(scene.id, move, fell, d.hero ? heroName(d.hero) : 'That'), { tap, first: { fell } });
  if (!good) return;
  emptyDraft(scene.id);
  paintTalks();
}

/** The turn is played: the next one is put together anew. */
function emptyDraft(id) {
  const d = view.drafts.get(id);
  if (d) Object.assign(d, { total: '', help: false, token: null, fits: undefined, claim: '' });
  // A field keeps what is in it through a draw, so it is emptied by hand.
  for (const part of ['total', 'claim']) {
    const field = document.querySelector(`[data-keep="talk:${CSS.escape(id)}:${part}"]`);
    if (field) field.value = '';
  }
}

/* ---- what a hero holds, and what the DM hands out ---- */

let bag = null;             // { key, list, events, pages }: the hand as last read

/** What was learned or handed out since is in it too: read again with every step of the talk. */
async function fillBag() {
  const mine = bag;
  const was = JSON.stringify([mine.events, mine.pages]);      // before the read: the log is one list, and grows in place
  try {
    const [events, pages] = await Promise.all([logOf(OF_HAND), db.list('pages')]);
    Object.assign(mine, { events, pages, list: true });
    if (bag === mine && was !== JSON.stringify([events, pages])) paintTalks();
  } catch { if (bag === mine && !mine.list) bag = null; }
}

function hand(scene, d, spent, set) {
  const key = `${scene.id}:${d.hero}`;
  if (bag?.key !== key) {
    bag = { key, list: null };
    fillBag();
  }
  const given = scene.tokens.filter((t) => t.heroId === d.hero);
  const list = bag?.list ? handOf({ events: bag.events, pages: bag.pages, heroId: d.hero, given, played: [...spent] }).filter((t) => !spent.has(t.id)) : [];
  const who = heroName(d.hero);
  return [
    bag?.list ? null : fine('Looking.'),
    bag?.list && !list.length ? fine(`${who} has nothing to play yet.`) : null,
    el('div', { class: 'talk-ways' }, list.map((t) => el('button', { type: 'button', class: 'talk-pick', 'aria-pressed': String(d.token?.id === t.id), onClick: () => set({ token: d.token?.id === t.id ? null : t, fits: undefined }) },
      el('strong', {}, t.text), el('small', {}, rules.tokens[t.kind]?.name)))),
    el('div', { class: 'talk-give' }, el('div', { class: 'talk-pair' },
      line(`${scene.id}:give`, `Hand ${who} something`, d.giveText, (v) => { d.giveText = v; }, { hint: 'A stolen ledger', tail: el('small', {}, `${who} reads this`) }),
      pick(`${scene.id}:giveKind`, 'What it is', Object.entries(rules.tokens).map(([k, t]) => [k, t.name]), d.giveKind, (v) => { d.giveKind = v; })),
    btn('Hand it over', () => handOver(scene, d.hero, d.giveKind, d.giveText), { name: `Hand it to ${who}` }))];
}

/** The words go to that hero's phone. A thing nobody has named yet is asked about first. */
async function handOver(scene, heroId, kind, text) {
  let words = clean(text).slice(0, LONG);
  if (!words) { toast('Say what it is', 'warn'); return false; }
  const veiled = (await db.list('drawer').catch(() => [])).filter((r) => r.state === 'veiled' && clean(r.thing?.name));
  const named = veiled.find((r) => words.toLowerCase().includes(clean(r.thing.name).toLowerCase()));
  if (named) {
    const look = clean(named.cover?.name) || 'something unknown';
    const way = await askVeil(`${heroName(heroId)} doesn't know that name yet. They call it ${look}.`);
    if (!way) return false;
    if (way === 'look') words = words.replace(new RegExp(`(?:\\b(?:the|an?)\\s+)?${clean(named.thing.name).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`, 'gi'), () => look);
  }
  const good = await press(scene.id, `give:${heroId}:${kind}:${words}`, (mark) => changeScene(talk(scene.id), (now) => (now.state !== 'live' ? now : { ...now,
    tokens: [...now.tokens, { id: `tok-${mark.act}`, heroId, kind, text: words, tags: tagsOf(kind, words, rules), sessionId: sessionNow() }] }), { act: mark.act }), { tap: `talk:${scene.id}:give` });
  if (good) {
    draftFor(scene).giveText = '';
    const field = document.querySelector(`[data-keep="talk:${CSS.escape(scene.id)}:give"]`);
    if (field) field.value = '';
    toast(`${heroName(heroId)} has it`, 'ok');
    paintTalks();
  }
  return good;
}

/** 'look', 'name' or null. */
function askVeil(words) {
  return new Promise((answer) => {
    const end = (what) => { box.close(); box.remove(); answer(what); };
    const box = el('dialog', { class: 'panel talk-veil', 'aria-label': 'That name is not known yet', onCancel: (e) => { e.preventDefault(); end(null); } }, el('p', {}, words),
      el('div', { class: 'btnrow' }, btn('Use that', () => end('look'), { kind: 'small' }), btn('Tell the name', () => end('name')), btn('Never mind', () => end(null))));
    document.body.append(box);
    box.showModal();
  });
}

/* ---- the row for the hand ---- */

function byTheHand(scene) {
  const nudge = (words, by) => btn(words, () => gather(scene.id, by), { keep: `talk:nudge:${words}`, off: turning.has(scene.id) });
  const clock = (name, words) => el('span', { class: 'talk-clock' }, el('span', { class: 'eyebrow' }, words),
    btn('−', () => gather(scene.id, { [name]: -1 }), { name: `${words} down`, keep: `talk:${name}:down` }), el('strong', {}, String(shownClock(scene, name))),
    btn('+', () => gather(scene.id, { [name]: 1 }), { name: `${words} up`, keep: `talk:${name}:up` }));
  const enter = () => shorthand(scene);
  return el('div', { class: 'talk-hand' }, el('div', { class: 'btnrow' }, clock('interest', 'Interest'), clock('patience', 'Patience')),
    el('div', { class: 'btnrow' }, nudge('Warmer', { feel: { affection: 1 } }), nudge('Colder', { feel: { affection: -1 } }), nudge('More afraid', { feel: { fear: 1 } }), nudge('Calmer', { feel: { fear: -1 } }),
      btn('Take the last one back', () => stepBack(scene), { keep: `talk:back:${scene.id}`, off: busy.has(scene.id) || !scene.before || !scene.turns.length })),
    tick(`${scene.id}:showInterest`, 'Players see how interested they are', scene.showInterest === true, (on) => lay(scene.id, `showInterest:${on}`, (now) => ({ ...now, showInterest: on }), { tap: `talk:${scene.id}:lean` })),
    line(`${scene.id}:short`, 'Or type it', view.short, (v) => { view.short = v; }, { hint: 'appeal 17, patience -1, back', enter }));
}

/** A turn, to tell it from another: its number comes again after a step back, and other words may be kept for it. */
const turnText = (t) => JSON.stringify(t, (k, v) => (k === 'replies' ? undefined : v));

/** The last turn on this screen, and no other: one that came since is not what was pressed. */
async function stepBack(scene) {
  const tap = `talk:${scene.id}:back`;
  if (secondTap(tap)) return;
  if (!(await handIn(scene.id))) return;
  const last = talk(scene.id)?.turns.at(-1);
  const n = last?.n;
  const good = await change(scene.id, `back:${n}`, (now) => (turnText(now.turns.at(-1)) === turnText(last) ? takeBack(now)
    : { scene: now, refused: 'other_turn' }), { tap });
  if (good) logAfter('social_turn', { sceneId: scene.id, n, back: true }, { characterId: null, campaignId: scene.campaignId });
}

async function shorthand(scene) {
  const out = readShort(view.short, scene, rules);
  if (out.why) { toast(out.why, 'warn'); return; }
  const d = draftFor(scene);
  view.short = '';
  const field = document.querySelector(`[data-keep="talk:${CSS.escape(scene.id)}:short"]`);
  if (field) field.value = '';
  if (out.do === 'stance') { d.stance = out.stance; paintTalks(); }
  if (out.do === 'back') await stepBack(scene);
  if (out.do === 'end') startEnd(scene, out.deal);
  if (out.do === 'token') await handOver(scene, d.hero, out.kind, out.text);
  if (out.do === 'hand') {
    if (out.change.answer || out.change.say) await objection(scene, out.change);
    else gather(scene.id, out.change);
  }
  if (out.do === 'turn') await tableTurn(scene, { total: out.total }, { approach: out.approach, stance: out.stance || d.stance, find: out.find || d.find });
}

/* ---- the folds ---- */

const wayName = (a) => rules.approaches[a]?.name || a;

function whoTheyAre(scene) {
  const id = scene.speaker;
  const who = scene.people[id];
  const kind = rules.archetypes[who.archetype] || rules.archetypes.keeper;
  const list = (title, all, what) => (all.length ? [el('span', { class: 'eyebrow' }, title), el('ul', {}, all.map((x) => el('li', {}, el('span', { class: 'grow' }, el('strong', {}, `${wayName(x.approach)}: `), x.text),
    x.found ? el('span', { class: 'chip ok' }, 'They know') : btn('They found out', () => objection(scene, { find: x.id }), { name: `They found out ${what}: ${x.text}` }))))] : []);
  return [el('p', {}, el('strong', {}, `${kind.name}. `), kind.does), scene.after ? el('p', {}, 'The party is after: ', scene.after) : null,
    el('div', { class: 'talk-said' }, ...list('What moves them', who.motivations || [], 'what moves them'), ...list('What puts them off', who.pitfalls || [], 'what puts them off')),
    (who.gates || []).length ? el('ul', {}, who.gates.map((g) => el('li', {}, `When they are ${gateWords(g)}: ${g.text}.`, g.open ? ' It has come to that.' : ''))) : null];
}

function wasShown(scene) {
  const claims = scene.claims || [];
  if (!scene.facts.length && !claims.length) return [fine('Nothing yet. What answers them is kept here, and what was claimed.')];
  return [
    ...scene.facts.map((f) => el('div', { class: 'talk-fact' }, el('p', {}, el('strong', {}, `${rules.tokens[f.kind]?.name || 'Fact'}: `), f.text),
      claims.filter((c) => !c.caught && c.turn < f.turn).map((c) => el('div', { class: 'desk-row' }, el('span', { class: 'grow' }, `Claimed before it: "${c.text}"`),
        btn('This shows it was a lie', () => change(scene.id, `lie:${c.id}:${f.id}`, (now) => catchClaim(now, c.id, f.id, rules), { tap: `talk:${scene.id}:hand` }), { name: `This shows it was a lie: ${c.text}` }))))),
    claims.length ? el('ul', {}, claims.map((c) => el('li', {}, `Claimed: "${c.text}"`, c.caught ? el('span', { class: 'chip bad' }, 'It came out') : null))) : null];
}

const HANDS = { interest: 'Interest', patience: 'Patience' };
function handWords(scene, h) {
  const text = (id) => scene.objections.find((o) => o.id === id)?.text || 'something';
  return Object.entries(h).map(([k, v]) => (HANDS[k] ? `${HANDS[k]} ${sign(v)}` : k === 'suspicion' ? (v > 0 ? 'more suspicious' : 'less suspicious')
    : k === 'feel' ? Object.entries(v).filter(([, by]) => by).map(([axis, by]) => `${by > 0 ? 'more' : 'less'} ${AXIS[axis][0].toLowerCase()}`).join(', ')
      : k === 'speaker' ? `now talking to ${nameOf(scene, v)}` : k === 'answer' ? `answered "${text(v)}"` : k === 'say' ? `they said "${text(v)}"` : k === 'find' ? 'the party found something out'
        : k === 'claim' ? 'a lie came out' : '')).filter(Boolean).join(', ');
}
function turnByTurn(scene) {
  if (!scene.turns.length) return [fine('Nobody has tried anything yet.')];
  return [el('ol', { class: 'talk-turns' }, scene.turns.map((t) => el('li', { value: t.n }, t.hand ? `By your hand: ${handWords(scene, t.hand)}.`
    : [`${t.heroId ? heroName(t.heroId) : 'Somebody'}: ${wayName(t.approach)}, ${(rules.stances[t.stance]?.name || '').toLowerCase()}. `,
      t.result === 'token' ? `"${t.token?.text}" answered them.` : `${t.total} against DC ${t.dc}, ${RESULTS[t.result]}.`, el('small', {}, t.replies?.[scene.speaker]?.cue)])))];
}

/* ------------------------------------------------------------------ */
/* the end                                                             */
/* ------------------------------------------------------------------ */

async function startEnd(scene, deal = null) {
  if (gathered.has(scene.id)) await sendGathered(scene.id);
  const now = talk(scene.id);
  const out = endOf(now, { how: 'stopped', deal }, rules);
  if (out.refused) { toast(REFUSED[out.refused], 'warn'); return; }
  view.ending = { id: scene.id, deal: out.scene.end.deal, off: new Set(), faction: null, factionOn: null, tell: true, rumour: null, line: 0 };
  paintTalks();
}

/** The factions the one who speaks has a tie to: { f, seen }. `seen`: players can see the tie and the person. */
const tiedTo = (scene) => {
  const rec = person(scene.speaker);
  return tiesOf(rec).filter((t) => t.to.kind === 'factions').map((t) => ({ f: (camp?.factions || []).find((x) => x?.id === t.to.id), seen: t.shown === true && rec.shown !== false }))
    .filter((x, i, all) => x.f && all.findIndex((y) => y.f?.id === x.f.id) === i);
};

function endCard(scene) {
  const e = view.ending;
  const set = (patch) => { Object.assign(e, patch); paintTalks(); };
  const rec = person(scene.speaker);
  // Only a name that players can see goes round.
  const who = rec && rec.shown !== false ? rec.name : null;
  const how = isOver(scene) ? 'over' : 'stopped';
  const tied = tiedTo(scene);
  const pickd = tied.find((x) => x.f.id === e.faction) || tied[0] || null;
  const out = endOf(scene, { how, deal: e.deal, faction: pickd?.f.id || null, who }, rules);
  const deal = rules.deals[e.deal];
  const lines = rules.rumours[deal.id];
  const first = out.rumour;
  const rumour = e.rumour ?? (e.line ? lines[(lines.findIndex((l) => l.split('{who}').join(who || 'somebody') === first) + e.line) % lines.length].split('{who}').join(who || 'somebody') : first);
  const moved = scene.cast.filter((id) => out.by?.[id] && person(id));
  const by = out.faction?.by || 0;
  const stands = Number(pickd?.f.standing) || 0;
  // Told to everybody, it would tell them of the person, or of the tie, and how it ended.
  const factionOn = e.factionOn ?? !(pickd?.f.public && !pickd.seen);
  const saving = busy.has(scene.id);
  const end = () => press(scene.id, 'end', (mark) => finish(talk(scene.id), { how, deal: e.deal, faction: out.faction && factionOn ? out.faction.id : null, rumour: cap(clean(e.rumour ?? rumour)), tell: e.tell && Boolean(clean(e.rumour ?? rumour)),
    people: Object.fromEntries(scene.cast.map((id) => [id, !e.off.has(id)])) }, { act: mark.act, rules })).then((good) => { if (good || talk(scene.id)?.state === 'done') { view.ending = null; paintTalks(); } });
  return el('div', { class: 'talk-end', 'data-talk-end': scene.id }, el('h3', { tabindex: '-1' }, 'End the talk'), el('p', {}, el('strong', {}, scene.title)),
    el('div', { class: 'talk-ways', role: 'group', 'aria-label': 'How it ends' }, rules.deals.map((x, i) => (scene.simple && ![1, 4].includes(i) ? null : el('button', { type: 'button', class: 'talk-pick', 'aria-pressed': String(i === e.deal),
      'data-keep': `talk:deal:${i}`, onClick: () => set({ deal: i, rumour: null, line: 0 }) }, el('strong', {}, x.name), el('small', {}, x.does))))),
    el('span', { class: 'eyebrow' }, 'What goes with it'),
    moved.map((id) => tick(`${scene.id}:on:${id}`, `${nameOf(scene, id)} thinks ${out.by[id] > 0 ? 'better' : 'worse'} of the party: ${sign(out.by[id])}`, !e.off.has(id), (on) => { if (on) e.off.delete(id); else e.off.add(id); paintTalks(); })),
    by && tied.length > 1 ? pick(`${scene.id}:faction`, 'Whose faction', tied.map(({ f }) => [f.id, f.name]), pickd.f.id, (v) => set({ faction: v, factionOn: null })) : null,
    by ? tick(`${scene.id}:factionOn`, `${pickd.f.name}: ${sign(by)}, to ${standingWords(held(stands + by, -10, 10))}`, factionOn, (on) => set({ factionOn: on }),
      pickd.f.public ? 'Players see this change.' : null) : null,
    moved.length || by ? null : fine('Nobody thinks better or worse of the party for it.'),
    tick(`${scene.id}:tell`, 'A rumour goes round', e.tell, (on) => set({ tell: on })),
    e.tell ? el('div', { class: 'talk-pair' }, line(`${scene.id}:rumour`, 'The rumour', rumour, (v) => { e.rumour = v; }, { tail: el('small', {}, 'Everybody at the table can read this') }),
      btn('Another', () => { const field = document.querySelector(`[data-keep="talk:${CSS.escape(scene.id)}:rumour"]`); if (field) field.value = field.defaultValue; set({ rumour: null, line: e.line + 1 }); }, { name: 'Another rumour' })) : null,
    fine('The same request in the same way waits 24 hours, or as long as you say.'),
    ...troubles(scene.id),
    el('div', { class: 'btnrow' }, btn(saving ? 'Saving' : 'End it', end, { kind: 'small', off: saving, keep: `talk:endit:${scene.id}` }), btn('Go on talking', () => { view.ending = null; paintTalks(); }, { off: saving })));
}

/* ------------------------------------------------------------------ */
/* a person's fields in the World book                                 */
/* ------------------------------------------------------------------ */

const SIDES = { trust: ['trusting', 'distrustful'], respect: ['respectful', 'scornful'], fear: ['afraid', 'unafraid'], affection: ['fond of the party', 'cold to the party'], suspicion: ['suspicious', null] };
const STEPS = [[1, 'a little '], [3, ''], [5, 'deeply ']];
/** The step whose word a number has: 1, 3 or 5, on its side of nothing. */
const stepOf = (n) => { const x = Math.abs(n || 0); return Math.sign(n || 0) * (x === 0 ? 0 : x <= 2 ? 1 : x <= 4 ? 3 : 5); };
const gateWords = (g) => { const at = stepOf(g.at) || 1; return `${STEPS.find(([n]) => n === Math.abs(at))[1]}${(SIDES[g.axis] || SIDES.fear)[at < 0 ? 1 : 0]}`; };
const gateChoices = Object.entries(SIDES).flatMap(([axis, sides]) => sides.flatMap((word, i) => (word ? STEPS.map(([n, how]) => [`${axis}:${i ? -n : n}`, `${how}${word}`]) : [])));

/**
 * How somebody is in a talk. `save(fn)` runs `fn` on the person as they are
 * stored and resolves them as saved: only the one field that was typed is laid
 * over it, so a talk that ended meanwhile keeps what it wrote.
 */
export function personFields(who, save) {
  let now = who;
  const keep = (part) => `people:${who.id}:talk:${part}`;
  const write = async (fn) => { now = await save((n) => ({ ...n, social: fn({ ...(n.social && typeof n.social === 'object' ? n.social : {}) }) })); host.paint(); };
  const put = (fn) => write(fn).catch((err) => { toast(err.message || NOT_SAVED, 'bad'); host.paint(); });
  const text = (key, label, value, set, { hint = '', long = LONG } = {}) => {
    const field = el('input', { type: 'text', maxlength: String(long), value, placeholder: hint, 'data-keep': keep(key) });
    savedField(field, async (typed) => { await write((s) => set(s, clean(typed))); return clean(typed); });
    return el('label', { class: 'talk-line' }, el('span', { class: 'eyebrow' }, label), field);
  };
  const choose = (key, label, options, value, set) => el('label', { class: 'talk-line' }, el('span', { class: 'eyebrow' }, label),
    el('select', { 'data-keep': keep(key), onChange: (e) => put((s) => set(s, e.target.value)) }, options.map(([v, words, off]) => el('option', { value: v, selected: v === value, disabled: off || null }, words))));

  const entries = (key, title, other, hint) => {
    const s = now.social || {};
    const mine = Array.isArray(s[key]) ? s[key] : [];
    const taken = new Set((Array.isArray(s[other]) ? s[other] : []).map((x) => x.approach));
    const ways = Object.entries(rules.approaches).filter(([a]) => a !== 'probe').map(([a, w]) => [a, w.name, taken.has(a)]);
    const at = (fn) => (soc) => ({ ...soc, [key]: fn(Array.isArray(soc[key]) ? soc[key] : []) });
    return [el('span', { class: 'eyebrow' }, title), taken.size ? fine(`Not by ${listed([...taken].map((a) => wayName(a)))}: that is on the other list.`) : null,
      ...mine.map((x, i) => el('div', { class: 'talk-pair' },
        text(`${key}:${x.id}`, `Line ${i + 1}`, x.text || '', (soc, v) => at((all) => (v ? all.map((y) => (y.id === x.id ? { ...y, text: v } : y)) : all.filter((y) => y.id !== x.id)))(soc)),
        choose(`${key}:${x.id}:way`, 'The way', ways, x.approach, (soc, v) => at((all) => all.map((y) => (y.id === x.id ? { ...y, approach: v } : y)))(soc)),
        x.found ? el('span', { class: 'chip ok' }, 'The party knows') : null,
        btn('Remove', () => put(at((all) => all.filter((y) => y.id !== x.id))), { name: `Remove: ${x.text}` }))),
      mine.length < 3 ? text(`${key}:new:${mine.length}`, mine.length ? 'Another' : 'The first', '', (soc, v) => (v ? at((all) => (all.length >= 3 ? all
        : [...all, { id: `x${randomText()}`, text: v, approach: (ways.find(([a, , off]) => !off && !all.some((y) => y.approach === a)) || ways.find(([, , off]) => !off))[0], found: false }]))(soc) : soc), { hint }) : null];
  };

  function fields() {
    const s = now.social && typeof now.social === 'object' ? now.social : {};
    const kind = rules.archetypes[s.archetype] ? s.archetype : 'keeper';
    const gates = Array.isArray(s.gates) ? s.gates : [];
    const feel = (axis) => choose(axis, { respect: 'Respect', fear: 'Fear', affection: 'Affection' }[axis],
      [...[...STEPS].reverse().map(([n, how]) => [String(-n), cap(`${how}${SIDES[axis][1]}`)]), ['0', 'Nothing to speak of'], ...STEPS.map(([n, how]) => [String(n), cap(`${how}${SIDES[axis][0]}`)])],
      String(stepOf(s[axis])), (soc, v) => ({ ...soc, [axis]: Number(v) }));
    return [el('details', { class: 'desk-fold', 'data-keep': `fold:${keep('all')}`, 'data-opened': 'false' }, el('summary', {}, 'In a talk ', el('span', { class: 'book-readers' }, 'Only you can see this')),
      choose('archetype', 'What kind', Object.entries(rules.archetypes).map(([k, a]) => [k, a.name]), kind, (soc, v) => ({ ...soc, archetype: v })), fine(rules.archetypes[kind].does),
      choose('int', 'Intelligence', Array.from({ length: 30 }, (_, i) => [String(i + 1), String(i + 1)]), String(s.int || 10), (soc, v) => ({ ...soc, int: Number(v) })),
      fine('A cleverer person is harder to move. 15 and under is all the same.'),
      ...entries('motivations', 'What moves them', 'pitfalls', rules.archetypes[kind].motivations[0]?.text || ''),
      ...entries('pitfalls', 'What puts them off', 'motivations', rules.archetypes[kind].pitfalls[0]?.text || ''),
      el('span', { class: 'eyebrow' }, 'What it comes to'), fine('You are told when they feel that way. Nothing else happens by itself.'),
      ...gates.map((g) => el('div', { class: 'talk-pair' },
        choose(`gate:${g.id}:at`, 'When they are', gateChoices, `${g.axis}:${stepOf(g.at)}`, (soc, v) => { const [axis, n] = v.split(':'); return { ...soc, gates: (soc.gates || []).map((x) => (x.id === g.id ? { ...x, axis, at: Number(n) } : x)) }; }),
        text(`gate:${g.id}`, 'Then', g.text || '', (soc, v) => ({ ...soc, gates: v ? (soc.gates || []).map((x) => (x.id === g.id ? { ...x, text: v } : x)) : (soc.gates || []).filter((x) => x.id !== g.id) })),
        btn('Remove', () => put((soc) => ({ ...soc, gates: (soc.gates || []).filter((x) => x.id !== g.id) })), { name: `Remove: ${g.text}` }))),
      gates.length < 4 ? text(`gate:new:${gates.length}`, 'When they are afraid', '', (soc, v) => (v && (soc.gates || []).length < 4 ? { ...soc, gates: [...(soc.gates || []), { id: `g${randomText()}`, axis: 'fear', at: 3, text: v }] } : soc), { hint: 'gives up the guild' }) : null,
      el('span', { class: 'eyebrow' }, 'How the last talk left them'), el('div', { class: 'talk-pair' }, feel('respect'), feel('fear'), feel('affection')),
      fine('Trust goes by how friendly they are, which is above.'),
      s.suspicion > 0 ? el('div', { class: 'desk-row' }, el('span', { class: 'grow' }, `They suspect the party${strength(s.suspicion) ? `, ${strength(s.suspicion)}` : ''}.`),
        btn('Forget it', () => put((soc) => ({ ...soc, suspicion: 0 })), { name: 'They forget what they suspect' })) : null)];
  }
  // Made last: it draws at once, out of all that stands above.
  const host = selfPainting('data-talk-person', () => (rules ? fields() : [fine(noWords ? noWordsWhy() : 'Looking.')]), { class: 'talk-sheet' });
  if (!rules) talkWords().then((r) => { rules = r; noWords = !r; host.paint(); }, () => { noWords = true; host.paint(); });
  return host;
}
