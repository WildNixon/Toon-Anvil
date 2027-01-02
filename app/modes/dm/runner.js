/**
 * The live encounter runner.
 *
 * One initiative list holding the party and the monsters together, with HP,
 * conditions, round and turn tracking. This is the screen a DM keeps open
 * during a fight, so it is built for speed of use rather than completeness:
 * every common action is one click, and nothing needs a confirmation.
 *
 * Damage goes through applyDamage() in engine.js, the same function the
 * simulator and the player's sheet use. The DM's arithmetic and the game's
 * arithmetic are therefore the same arithmetic - including resistances, which
 * a hand-run fight usually forgets.
 *
 * A PLAYER'S HERO IS NOT COPIED INTO THE FIGHT. Their record is the one truth
 * for hit points, temporary hit points, conditions, concentration and death
 * saves. The row in the order shows that record (followHeroes), and Hit, Heal
 * and the condition buttons change it (changeHero). The fight owns the
 * monsters, the order and whose turn it is.
 *
 * SOLO, the fight itself lives here rather than in the database on purpose: an encounter
 * is scratch. It survives switching tabs, and is deliberately lost on reload,
 * which is the same promise the sandbox makes and for the same reason - a
 * half-finished fight silently resurrecting a week later helps nobody.
 *
 * AT A TABLE, the same state is published to the server after every change so
 * the players see the initiative order and their own turn. It is still the
 * DM's: only they can write it, the server enforces that, and closing the
 * table clears it. Until initiative is rolled a player is sent the heroes and
 * nobody else. Monster hit points are withheld from players by default -
 * and withheld by the SERVER, not by this renderer, because a number hidden in
 * the UI is still a number sitting in the payload.
 */

import { readiedIn, readyOver } from '../../core/ready.js';
import { el, getState, inWords, setState, sign, sources as sourcesNow, toast, watch } from '../../core/store.js';
import { bringing, rulesNow } from '../../core/given.js';
import { derive } from '../../core/derive.js';
import {
  applyDamage, DAMAGE_TYPES, settleDeathSaves, gainTemp, setExhaustion,
  conditionEnds, dropStances, endConcentration, keeps, oweSave, savesDue, startConcentration, upAgain,
} from '../../core/engine.js';
import { activeCampaign, rulesWait } from '../../core/campaign.js';
import { actionSheet, sheetPrompt } from '../../ui/kit.js';
import { addedWords, average, rollOwn } from '../../core/dice.js';
import { counted, laidOn } from '../../core/laid.js';
import { againstWords } from '../../core/conditions.js';
import { asHolder, fromHolder, instantiate } from '../../core/combatant.js';
import { cryptoRng } from '../../core/rng.js';
import { linesOf, log, logAfter, query, RULE_STAMPED, setContext, subscribe, tellLines } from '../../core/events.js';
import { byFace, isOn, settingsOf } from '../../core/tablerules.js';
import { standingAt } from '../../core/trackers.js';
import { CONDITIONS, CR_XP, SKILLS, encounterBudget, fightDifficulty } from '../../core/rules2024.js';
import { title } from '../../core/feats.js';
import * as rules3 from '../../core/fight.js';
import * as arena from '../../core/arena.js';
import * as grid from '../../core/grid.js';
import { changedKeys, changeRecord, db, CLIENT_ID } from '../../core/db.js';
import { bare, hand, newAct, readHeroes } from '../../core/hand.js';
import * as session from '../../core/session.js';
import * as sfx from '../../core/sfx.js';
import { show as showMoment, roundMoment } from '../../ui/moments.js';
import { FIGHT_PLACES } from '../../ui/art.js';
import { classOf, crest } from '../../ui/classes.js';
import { critTick } from '../../ui/crit-tick.js';
import { gauge } from '../../ui/charts/index.js';
import { editor } from '../../ui/charts/edit.js';
import { s } from '../../ui/charts/frame.js';

/* ------------------------------------------------------------------ */
/* state                                                               */
/* ------------------------------------------------------------------ */

export const state = {
  combatants: [],
  round: 0,
  turn: 0,
  started: false,
  // Off by default. A DM who wants the fight played with open numbers turns it
  // on; the usual case is that "how hurt is it" is part of the game.
  showMonsterHp: false,
  // The same for the Armor Class of whoever is no hero.
  showMonsterAc: false,
  // Which fight this is, from initiative to the end. Two fights in one night
  // both have a round one.
  fightId: null,
  // Who left it before it ended: the dead goblin a DM tidied away still
  // counts towards how hard it was and how it went.
  gone: [],
  // Effects with an end, the save being asked, and what the last step of the
  // turn did: core/fight.js says what each holds.
  timers: [],
  call: null,
  notes: null,
  // The casts whose save the DM has seen to, by the id of their line.
  asked: [],
  // And those made just before it began, which wait in it like any other.
  early: [],
  // How the saves of those in `asked` ended: owedCasts() in core/fight.js. No phone is sent it.
  casts: {},
  // Hits of the players that the DM has put on somebody, or put away.
  struck: [],
  blows: {},          // what became of the players' attacks: { [attack id]: the row it landed on, or '' for a miss }
  // Calls for a reaction the DM has answered: no other window asks again.
  heard: [],
  // What lies on whoever has no sheet, by row. At a table the server writes it.
  effects: null,
  // The chances the players are shown against each foe: core/foeodds.js. Null: none.
  odds: null,
  // Who the DM says stands near one with an aura: { [row]: [rows with the aura] }.
  // In the fight, so that every window of the DM's rolls and shows the same. No phone is sent it.
  near: {},
  // The stage: { on, gap } when the app keeps where everybody stands (core/arena.js), and what it keeps for the
  // DM alone: { moves: [{ id, words, before }], heard: [event id] }. No phone is sent the second.
  arena: null,
  arenaDm: null,
  // The place the DM picked (FIGHT_PLACES of ui/art.js), for the picture behind it. Null: the land of the region. Phones hear it with the initiative.
  where: null,
};

/** The one shared encounter. A table runs one fight at a time. */
export const SHARED_ID = 'current';

let seq = 0;
const nextId = () => `c${(seq += 1)}`;

export function reset() {
  seenTo(state.asked);
  state.combatants = [];
  state.round = 0;
  state.turn = 0;
  state.started = false;
  state.fightId = null;
  state.gone = [];
  state.timers = [];
  state.call = null;
  state.notes = null;
  state.asked = [];
  state.early = [];
  state.casts = {};
  begun = null;
  state.heard = [];
  state.struck = [];
  state.blows = {};
  steps = [];
  lastHp.clear();
  state.effects = null;
  state.odds = null;
  state.near = {};
  state.arena = null;
  state.arenaDm = null;
  state.where = null;
  lastBands.clear();
  openRows.clear();
  foeChecks.clear();
  typingHp = null;
  namedFor = null;
  lastActiveId = null;
  lastRound = 0;
  syncFightMood();
}

/* ------------------------------------------------------------------ */
/* ceremony                                                            */
/* ------------------------------------------------------------------ */

// What the last render showed, so THIS render can mark what changed: which
// row just became active, whose band just crossed, which round began. One
// set of latches for the module - the Stage and a player's rail on one
// seat must fire once, the same reason wasMyTurn lives in liveside.js.
let lastActiveId = null;
let lastRound = 0;
const lastBands = new Map();
const lastHp = new Map();     // what each bar showed, so a change can rise off it
let sweepId = null;

/** Who no player may know of yet: unmet() in tools/table.py, which has the last word. */
const unmet = () => (state.started ? [] : state.combatants.filter((c) => c.kind !== 'pc' || c.side === 'enemy')
  .map((c) => ({ name: c.name, kind: c.kind, characterId: c.characterId || null })));
setContext({ unmet });

/**
 * The fight's mood, as one attribute on the root. Transient by
 * construction: it is re-derived from state.started on every reset, adopt
 * and roll, never stored, and a player seat adopting an empty snapshot
 * drops it along with the fight.
 */
export function syncFightMood() {
  setContext({ fightId: state.started ? state.fightId : null });
  if (typeof document === 'undefined') return;
  if (state.started) document.documentElement.dataset.fight = 'on';
  else delete document.documentElement.dataset.fight;
}

/**
 * Called once per render of the runner: notes the turn and the round so
 * the rows can mark the new active combatant, and fires the round beat
 * when the round has turned. Both seats pass through here - the player's
 * read-only panel renders from the same adopted state.
 */
function noteTurn() {
  const current = state.started ? state.combatants[state.turn] : null;
  const id = current?.id || null;
  sweepId = id && id !== lastActiveId ? id : null;
  lastActiveId = id;
  if (state.started && state.round > lastRound && (lastRound > 0 || state.round === 1)) {
    showMoment(roundMoment(state.round));
    sfx.play(state.round === 1 ? 'fight-starts' : 'round');
  }
  lastRound = state.started ? state.round : 0;
}

/* ------------------------------------------------------------------ */
/* sharing                                                             */
/* ------------------------------------------------------------------ */

/**
 * What goes over the wire.
 *
 * `stat` - the monster's whole statblock - is deliberately dropped. It is
 * already in the compendium every client has, and serialising it would send a
 * few hundred kilobytes on every hit point of damage.
 */
export function snapshot() {
  return {
    id: SHARED_ID,
    round: state.round,
    turn: state.turn,
    started: state.started,
    showMonsterHp: Boolean(state.showMonsterHp),
    showMonsterAc: Boolean(state.showMonsterAc),
    fightId: state.fightId,
    gone: state.gone,
    timers: state.timers,
    call: state.call,
    notes: state.notes,
    asked: state.asked,
    ...(state.early.length ? { early: state.early } : {}),
    ...(Object.keys(state.casts).length ? { casts: state.casts } : {}),
    heard: state.heard,
    struck: state.struck,
    ...(Object.keys(state.blows).length ? { blows: state.blows } : {}),
    ...(state.effects ? { effects: state.effects } : {}),
    ...(state.odds ? { odds: state.odds } : {}),
    ...(Object.keys(state.near).length ? { near: state.near } : {}),
    ...(state.arena ? { arena: state.arena } : {}),
    ...(state.arenaDm ? { arenaDm: state.arenaDm } : {}),
    ...(state.where ? { where: state.where } : {}),
    combatants: state.combatants.map(({ stat, ...rest }) => rest),
  };
}

/** Every field snapshot() can have. A new one goes in here too, or it is never taken away again. */
const FIELDS = ['round', 'turn', 'started', 'showMonsterHp', 'showMonsterAc', 'fightId', 'gone', 'timers', 'call', 'notes', 'asked', 'early', 'casts', 'odds', 'near',
  'arena', 'arenaDm', 'where', 'heard', 'struck', 'blows', 'effects', 'combatants'];

/** Replace local state with what the server has. */
export function adopt(record) {
  if (!record) return false;
  if (record.fightId !== state.fightId) seenTo(state.asked);
  state.combatants = Array.isArray(record.combatants) ? record.combatants : [];
  state.round = record.round || 0;
  state.turn = record.turn || 0;
  state.started = Boolean(record.started);
  state.showMonsterHp = Boolean(record.showMonsterHp);
  state.showMonsterAc = record.showMonsterAc === true;
  state.fightId = record.fightId || null;
  state.gone = Array.isArray(record.gone) ? record.gone : [];
  state.timers = Array.isArray(record.timers) ? record.timers : [];
  state.call = record.call && Array.isArray(record.call.targets)
    ? { ...record.call, answers: record.call.answers || {} } : null;
  state.notes = record.notes || null;
  state.asked = Array.isArray(record.asked) ? record.asked : [];
  state.early = Array.isArray(record.early) ? record.early : [];
  state.casts = record.casts && typeof record.casts === 'object' ? record.casts : {};
  state.heard = Array.isArray(record.heard) ? record.heard : [];
  state.struck = Array.isArray(record.struck) ? record.struck : [];
  state.blows = record.blows && typeof record.blows === 'object' ? record.blows : {};
  state.effects = record.effects || null;
  state.odds = record.odds || null;
  state.near = record.near && typeof record.near === 'object' ? record.near : {};
  state.arena = record.arena && typeof record.arena === 'object' ? record.arena : null;
  state.arenaDm = record.arenaDm && typeof record.arenaDm === 'object' ? record.arenaDm : null;
  state.where = typeof record.where === 'string' ? record.where : null;
  // Keep the id counter ahead of whatever arrived, or the next combatant
  // added collides with one already in the list.
  for (const c of state.combatants) {
    const n = Number(String(c.id || '').replace(/^c/, ''));
    if (Number.isFinite(n) && n > seq) seq = n;
    // Records from before sides existed: PCs fight FOR the party, everything
    // else against it, exactly as every fight had silently assumed.
    if (c.side !== 'ally' && c.side !== 'enemy') {
      c.side = c.kind === 'pc' ? 'ally' : 'enemy';
    }
  }
  syncFightMood();
  return true;
}

/** Set (or clear) what a combatant is concentrating on. */
export function setConcentration(id, what) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return;
  const spell = (what || '').trim() || null;
  if (spell !== c.concentrating) Object.assign(c, fromHolder(spell ? startConcentration({}, spell).hero : {}));
}

/** Flip a non-PC combatant between fighting for and against the party. */
export function toggleSide(id) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c || c.kind === 'pc') return;
  c.side = c.side === 'enemy' ? 'ally' : 'enemy';
}

/**
 * Place a combatant on the battle board. Coordinates are normalized 0..1
 * (the pin convention) and CLAMPED here - the board is the one writer, and
 * a token must never leave the map no matter what a drag reports. `mapId` is
 * the map it stands on: on any other it has no place.
 */
export function setTokenPosition(id, x, y, mapId = null) {
  const c = state.combatants.find((v) => v.id === id);
  if (!c) return;
  c.x = Math.min(1, Math.max(0, Number(x) || 0));
  c.y = Math.min(1, Math.max(0, Number(y) || 0));
  if (mapId) c.mapId = mapId;
}

/** Has the DM put this fighter on that map? Before there were several, a token
 * did not say which it was on, and it was on the only one. */
export const standsOn = (c, mapId) => Number.isFinite(c.x) && Number.isFinite(c.y)
  && (!c.mapId || c.mapId === mapId);

/** Another map is coming to the table: tokens that do not say so are on this one. */
export async function tokensStayOn(mapId) {
  const late = (list) => (list || []).filter((c) => Number.isFinite(c.x) && !c.mapId);
  if (state.combatants.length) {
    for (const c of late(state.combatants)) c.mapId = mapId;
    await publish({ quiet: true });
    return;
  }
  const there = await pull();
  if (!late(there?.combatants).length) return;
  await changeRecord('encounters', there, (now) => {
    for (const c of late(now.combatants)) c.mapId = mapId;
    return now;
  });
}

/** Is this encounter shared with a table, or scratch in this browser? */
export function isShared() { return session.isOpen(); }

/**
 * Push the current state to the server.
 *
 * Never throws and never blocks the UI: a DM mid-fight should not have a
 * button stop working because the network hiccuped. A failed publish leaves
 * the DM's own screen correct and the players a beat behind, which is the
 * right way round - but only if the DM is TOLD. It used to fail in silence,
 * and five phones sat on a dead turn while the DM's screen looked perfect.
 * So a failure is a state with listeners, it is retried until it lands, and
 * the Stage says so for as long as it is true.
 */
const RETRY_MS = 3000;
let base = null;          // the server's copy this browser last read or wrote
let settled = null;       // our own fight at that moment: what differs is unsent
let sending = null;       // the send in flight: one at a time, newest wins
let sendAgain = false;
let retryTimer = null;
let trouble = null;       // why the players are behind, or null when they are not
let unread = false;       // the server's fight could not be read, so ours is not news
const sendWatchers = new Set();

/** Why the players are not seeing this fight, or null when they are. */
export function sendTrouble() { return trouble; }

/** Called whenever that answer changes. Returns unsubscribe. */
export function onSendTrouble(fn) {
  sendWatchers.add(fn);
  return () => sendWatchers.delete(fn);
}

function setTrouble(next, { quiet = false } = {}) {
  if (next === trouble) return;
  const was = trouble;
  trouble = next;
  if (next && !was) toast(next, 'bad');
  if (!next && was && !quiet) toast('The players are up to date again', 'ok');
  for (const fn of sendWatchers) {
    try { fn(trouble); } catch { /* one watcher must not stop the rest */ }
  }
}

/** What a hero's record decides, in a row. See heroNumbers(). */
const HERO_FIELDS = new Set(['level', 'name', 'ac', 'hp', 'hpMax', 'temp',
  'conditions', 'concentrating', 'concentrationId', 'initDice', 'concentrationSaves', 'concentrationLast', 'resistances', 'immunities', 'exhaustion',
  'initMod', 'initAdvantage', 'initDisadvantage', 'vulnerabilities']);

/**
 * The fight as something to compare. A hero's own numbers are left out: they
 * are saved in the hero. A second Stage tab that only heard about a hit on a
 * phone used to find its fight "changed", and sent its own old turn.
 */
function fightKey(snap) {
  return JSON.stringify(snap, function part(k, v) {
    // The effects are the server's, so they are never news from here.
    return (HERO_FIELDS.has(k) && isLinked(this)) || (k === 'effects' && this.fightId !== undefined) ? undefined : v;
  });
}

/**
 * The same without the odds. Every window of the DM's works those out by itself,
 * so nobody pressed anything: they are no step to lose, and no reason to lose one.
 */
const stepKey = (snap) => fightKey({ ...snap, odds: undefined });

/** Two copies of the server's, with nothing between them but the odds and who wrote? */
function onlyOdds(one, other) {
  const plain = ({ edit, by, updatedAt, odds, ...rest }) => stepKey(Object.fromEntries(Object.entries(rest).sort(([a], [b]) => (a < b ? -1 : 1))));
  return plain(one) === plain(other);
}

/** Is there something here that the server has not been given? */
function unsent() {
  return settled ? fightKey(snapshot()) !== fightKey(settled)
    : state.started || state.combatants.length > 0;
}

const moveWatchers = new Set();

/** Called when this browser took over a fight changed in another one. */
export function onFightMoved(fn) {
  moveWatchers.add(fn);
  return () => moveWatchers.delete(fn);
}

/** Take the server's fight for ours. Null: there is none any more. */
function settle(record) {
  // Copied, because the rows on the screen are changed in place.
  base = record && structuredClone(record);
  if (record) adopt(record); else reset();
  settled = record && structuredClone(snapshot());
  // After that line, so that who is out of the call goes to the server too.
  outOfCall(paid.get(state.call?.id) || []);
}

function settleAndTell(record) {
  settle(record);
  for (const fn of moveWatchers) {
    try { fn(); } catch { /* one watcher must not stop the rest */ }
  }
}

function retryLater(fn) {
  clearTimeout(retryTimer);
  retryTimer = setTimeout(fn, RETRY_MS);
}

/**
 * `quiet` leaves out the word to the DM when another window got there first,
 * for a caller that does its step again by itself. The answer then has
 * `moved`: the other window's fight is the one on this screen now. `lost` says
 * that a step of this window went with it, and not only the odds.
 */
export async function publish({ quiet = false } = {}) {
  if (!isShared()) runClock();
  if (!isShared() || !session.isDm()) {
    // The table closed under a failing send: there is nobody left to tell.
    clearTimeout(retryTimer);
    unread = false;
    setTrouble(null, { quiet: true });
    return { ok: false, skipped: true };
  }
  // Not having READ the shared fight is not the same as it being empty. A DM
  // who reloaded on a bad connection used to publish their blank screen over
  // the fight everybody was in the middle of.
  if (unread) return { ok: false, error: trouble };
  state.odds = oddsNow();
  // Whoever fell or left trades blows with nobody.
  const board = grid.boardOf(state);
  if (board) placeRows(grid.engage(board, state.combatants)); else if (arena.isOn(state)) placeRows(arena.tidy(state.combatants));
  stage.goesOut?.();
  // Skip a write that would change nothing. Callers publish after every redraw
  // - including tab switches - and each redundant write bumps the revision and
  // wakes every client at the table for no reason.
  if (!sending && !unsent()) return { ok: true, unchanged: true };
  if (sending) { sendAgain = true; return sending; }
  sending = send();
  let out = null;
  try { out = await sending; } finally { sending = null; }
  if (out.moved && out.lost && !quiet) {
    toast('The fight was changed in another window and is shown as it is now. '
      + 'Your last step was not kept: do it again if you still want it.', 'warn');
  }
  // Who had their blow already is out of the save in the fight taken over: the table has to hear of it.
  if (out.moved && unsent()) publish({ quiet: true });
  return out;
}

// Who works out the chances the players are shown: fightdesk.js, which no phone has.
let chances = null;
export function oddsBy(desk) { chances = desk; }

/**
 * The chances as they go out with the fight: none before it began and none where
 * the DM shows none. A table that never chose shows numbers. While nobody knows yet
 * what the rules of this table are, nothing is worked out and what is there stays.
 */
function oddsNow() {
  const { tableRules, characters } = getState();
  const show = settingsOf(tableRules, 'odds')?.show || 'numbers';
  if (!state.started || show === 'hidden') return null;
  if (tableRules === undefined || !chances || !rules) return state.odds;
  try {
    return chances.work(state, { show, heroes: characters || [], sources: rules, monsters: blocks, naturals: byFace(tableRules, 'save') });
  } catch (err) {
    // The fight goes out all the same. A phone without a chance says nothing of one.
    console.warn('The odds could not be worked out', err);
    return null;
  }
}

/**
 * One write, on top of the fight it was made from. Every write is numbered,
 * and the server compares the number: a fight older than the one it holds is
 * answered with 409, never written over it.
 */
async function put(fight) {
  const body = { ...fight, edit: (base?.edit || 0) + 1, by: CLIENT_ID };
  try {
    return await db.put('encounters', body, base || {}, { check: true, knows: FIELDS });
  } catch (err) {
    // Nothing there yet, and we did not think there was: this is the first.
    if (err.status === 404 && !base) return db.put('encounters', body);
    // Our own last write landed and only the answer was lost: go on from it.
    if (err.stored?.by === CLIENT_ID && err.stored.edit === body.edit) {
      base = err.stored;
      return put(fight);
    }
    // Another window sent only its odds meanwhile: ours goes on top of them, if there is still anything to say.
    if (err.status === 409 && err.stored && base && onlyOdds(base, err.stored)) {
      base = err.stored;
      return JSON.stringify(fight.odds) === JSON.stringify(base.odds) && stepKey(fight) === stepKey(settled || {}) ? base : put(fight);
    }
    if (err.status === 404) err.stored = null;
    else if (err.status !== 409 || !err.stored) throw err;
    err.moved = true;
    throw err;
  }
}

async function send() {
  try {
    do {
      sendAgain = false;
      // Rows are changed in place, so keep a copy of what was sent.
      const sent = structuredClone(snapshot());
      // eslint-disable-next-line no-await-in-loop
      base = await put(sent);
      if (begun && !begun.saved && base?.fightId === begun.fight) begun.saved = Date.now();
      state.effects = base?.effects || null;
      settled = sent;
    } while (sendAgain && unsent());
    clearTimeout(retryTimer);
    setTrouble(null);
    return { ok: true };
  } catch (err) {
    if (err.moved) {
      clearTimeout(retryTimer);
      chances?.forget();
      const lost = settled ? stepKey(snapshot()) !== stepKey(settled) : state.started || state.combatants.length > 0;
      settleAndTell(err.stored);
      setTrouble(null, { quiet: true });
      return { ok: false, moved: true, lost };
    }
    const why = String(err.message || err);
    if (err.refused) {
      // Asking again will not change a no.
      clearTimeout(retryTimer);
      setTrouble(`The table refused this fight, so players see an old one: ${why}`);
    } else {
      setTrouble('Players are not getting this fight - they still see the last one that arrived');
      retryLater(() => publish());
    }
    return { ok: false, error: why };
  }
}

/** Is this browser's fight newer than the one on the server? */
export function hasUnsent() { return Boolean(trouble) && !unread; }

/** Read the shared encounter. Throws when it cannot be read. */
export const pull = session.sharedFight;

/**
 * The DM's catch-up when the Stage opens: take over the shared fight.
 *
 * Skipped while a send is failing, because then THIS copy is the newer one
 * and adopting would throw away every hit since. When the read itself fails,
 * publishing is held until one succeeds; `onReady` fires when it does.
 */
export function recover(onReady = null) {
  if (onReady) whenRead.add(onReady);
  // One read for everybody who asks meanwhile. Two would each put their own
  // answer in place, and the later one takes away what was added after the
  // other.
  recovering ??= readShared().finally(() => { recovering = null; });
  return recovering;
}
let recovering = null;
const whenRead = new Set();

async function readShared() {
  if (sending) await sending;
  if (hasUnsent()) { publish(); whenRead.clear(); return; }
  const had = base;
  const mine = fightKey(snapshot());
  try {
    const shared = await pull();
    // Something here was changed or sent while the answer was on its way, so
    // the answer may be the older one.
    if (base !== had || sending || hasUnsent()) { await readShared(); return; }
    if (fightKey(snapshot()) === mine) {
      if (shared) settle(shared); else { base = null; settled = null; }
    } else if (Boolean(shared) !== Boolean(had) || shared?.edit !== had?.edit) {
      settleAndTell(shared);
      toast('The fight was read again and is shown as it is now. Your last step was not kept: do it again if you still want it.', 'warn');
    }
    if (unread) { unread = false; clearTimeout(retryTimer); setTrouble(null); }
    whenRead.clear();
  } catch {
    unread = true;
    setTrouble('The shared fight could not be read, so nothing here is sent to players yet');
    retryLater(async () => {
      const waiting = [...whenRead];
      await recover();
      if (!unread) waiting.forEach((fn) => fn());
    });
  }
}

/**
 * Another window changed the fight: show that one. Anything here still unsent
 * is left alone, because publish() finds out by itself whether it fits.
 */
export async function hearFight() {
  if (sending) await sending;
  if (!isShared() || unread || hasUnsent() || unsent()) return;
  const had = base;
  const shared = await pull().catch(() => had);
  // It moved while it was being read, by a press here or by other news, so
  // nobody can say which copy is newer. Read it again.
  if (base !== had || sending) { await hearFight(); return; }
  if (shared === had || unsent()) return;
  settle(shared);
}

/**
 * Add to the fight from anywhere but the Stage's own buttons. The Stage opens
 * by reading the shared fight, and may still be reading it, so what is added
 * has to be in that one first: read it, add, and send. False when it could not
 * be read, and nothing was added. A send that fails is retried, and the Stage
 * says so.
 */
export async function bringToFight(add) {
  if (!isShared()) { add(); return true; }
  for (let tries = 0; tries < 5; tries += 1) {
    // eslint-disable-next-line no-await-in-loop
    await recover();
    if (unread) break;
    add();
    // eslint-disable-next-line no-await-in-loop
    if (!(await publish({ quiet: true })).moved) return true;
  }
  toast('The fight could not be read, so nothing was added. Try again.', 'bad');
  return false;
}

/** Clear the shared encounter as well as the local one. */
export async function clearShared() {
  reset();
  if (sending) await sending;
  const was = [base, settled];
  base = null;
  settled = null;
  if (!isShared() || !session.isDm()) return;
  // If this fails, the empty fight here is what is unsent, and the redraw
  // that follows publishes it. That one reports its own failure.
  try { await db.del('encounters', SHARED_ID); } catch { if (!base) [base, settled] = was; }
}

/**
 * How hurt something looks when the numbers are hidden.
 *
 * Mirrors hp_band() in tools/table.py. The server is the one that decides what
 * a player receives; this exists so the DM's own screen can preview the band
 * their players are seeing.
 */
export function band(c) {
  if (c.band) return c.band;
  if ((c.hp ?? 0) <= 0) return 'down';
  const frac = c.hpMax ? c.hp / c.hpMax : 1;
  if (frac <= 0.5) return 'bloodied';
  if (frac < 1) return 'hurt';
  return 'unhurt';
}

/**
 * Run `fn`, and keep the turn marker on whoever it was already on.
 *
 * state.turn is an INDEX, so anything that reorders or shortens the list
 * moves it onto a different creature without touching it. That is how
 * "remove the dead goblin" - the most-pressed button in a fight - could
 * silently skip somebody's turn.
 *
 * If the marked combatant is the one that left, the index stays put and
 * is clamped into range, which lands it on whoever is next in order.
 */
function keepTurn(fn) {
  const whose = state.combatants[state.turn]?.id ?? null;
  fn();
  if (!state.combatants.length) { state.turn = 0; return; }
  const at = state.combatants.findIndex((c) => c.id === whose);
  if (at >= 0) state.turn = at;
  else if (state.turn >= state.combatants.length) state.turn = 0;
}

/**
 * Put a combatant into the fight - and, if the fight is already running,
 * into the ORDER.
 *
 * rollInitiative() is only offered before the first round, so anything
 * arriving later kept init:null, sorted to the bottom on `b.init ?? -99`,
 * rendered as "--" and never acted. The prepared-encounter drawer exists
 * to drop monsters into a running fight, so its whole reason for being
 * quietly did nothing. A monster that walks in is a monster in the order,
 * and the DM should not have to think about it.
 */
function admit(combatant) {
  state.combatants.push(combatant);
  if (!state.started) { takeRolls(); return combatant; }
  if (combatant.init === null) combatant.init = initFor(combatant, cryptoRng('init'));
  // Sorting renumbers everybody, so the marker rides across by identity.
  keepTurn(sort);
  return combatant;
}

/** How this table rolls initiative and who wins a tie. */
const order = () => settingsOf(getState().tableRules, 'initiative');
const bySides = () => order()?.rolls === 'sides';

/** Initiative for one of them, with the advantage or disadvantage they have. */
const rollFor = (c, rng) => rollOwn(c.characterId ? { mod: c.initMod, advantage: c.initAdvantage,
  disadvantage: c.initDisadvantage, dice: c.initDice }
  : laidOn(c.initMod, { effects: state.effects?.[c.id], conditions: c.conditions }, 'initiative', 'check', 'check:dex'), {}, rng).total;

/**
 * Several of one kind, added together, act together: one roll for all of
 * them, as the rulebook advises and as every DM with six goblins does.
 */
function initFor(c, rng) {
  if (bySides()) return rules3.sideNumber(state.combatants, c) ?? rng.die(20);
  const first = c.group && state.combatants.find((x) => x !== c && x.group === c.group && x.init !== null);
  return first ? first.init : rollFor(c, rng);
}

/* ---------- initiative the players rolled themselves ---------- */

// What each hero last rolled on their own phone for the fight being set up.
let rolled = new Map();
// A tap on Initiative an hour ago was not for this fight.
const ROLL_KEEPS_MS = 15 * 60 * 1000;

/**
 * The rolls that belong to the next fight, from the Story: each hero's last
 * one since a fight began or ended. The order of the log decides that, not
 * the clocks, because every phone has its own.
 */
export function rollsFor(events, now = Date.now()) {
  const out = new Map();
  for (const ev of events || []) {
    if (ev.type === 'encounter_start' || ev.type === 'encounter_end') out.clear();
    const total = ev.payload?.total;
    if (ev.type === 'initiative' && ev.characterId && Number.isFinite(total)
      && now - Date.parse(ev.ts) < ROLL_KEEPS_MS) out.set(ev.characterId, total);
  }
  return out;
}

/** Put them in the rows. A number the DM typed stays. True when one changed. */
export function takeRolls(rolls = rolled) {
  rolled = rolls;
  if (state.started || bySides()) return false;       // one roll for the side, and it is the DM's
  let changed = false;
  for (const c of state.combatants) {
    const total = c.kind === 'pc' ? rolled.get(c.characterId) : undefined;
    if (total === undefined || c.initBy === 'dm' || c.init === total) continue;
    c.init = total;
    c.initBy = 'player';
    changed = true;
  }
  if (changed) sort();
  return changed;
}

/** Read the players' rolls while the DM is setting up. True when a row changed. */
export async function hearRolls() {
  if (!isShared() || !session.isDm() || state.started) return false;
  const events = await query({
    type: ['initiative', 'encounter_start', 'encounter_end'], limit: 60,
  }).catch(() => null);
  return Boolean(events) && takeRolls(rollsFor(events));
}

/**
 * The DM's own number, before the fight or in it. Nobody loses their turn by
 * it: the marker stays on whoever is up. Null lets the app roll after all.
 */
export function setInitiative(id, value) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c || (value === null && state.started)) return;
  c.init = value;
  c.initBy = value === null ? null : 'dm';
  keepTurn(sort);
}

/** The part of a row that belongs to the hero and not to the fight. */
function heroNumbers(character, d) {
  return {
    level: d.level,
    name: character.name || 'Unnamed',
    ac: d.ac,
    hp: d.hp.current,
    hpMax: d.hp.max,
    temp: d.hp.temp || 0,
    conditions: [...(d.conditions || [])],
    ...fromHolder({ ...character, concentration: d.concentration }),
    resistances: d.resistances || [],
    immunities: d.immunities || [],
    vulnerabilities: d.vulnerabilities || [],
    exhaustion: d.exhaustion,
    initMod: d.initiative,
    initAdvantage: Boolean(d.initiativeAdvantage),
    initDisadvantage: Boolean(d.initiativeDisadvantage),
    initDice: d.initiativeDice,
  };
}

/** Add a player character, deriving its real numbers. */
export function addCharacter(character, sources) {
  const d = derive(character, sources);
  admit({
    id: nextId(),
    kind: 'pc',
    characterId: character.id,
    side: 'ally',
    init: null,
    notes: '',
    ...heroNumbers(character, d),
  });
}

/* ------------------------------------------------------------------ */
/* heroes: the row follows the record                                  */
/* ------------------------------------------------------------------ */

let saved = new Set();     // which heroes have a record right now
let rules = null;          // the sources derive() needs, from the last draw
let blocks = [];           // and the stat blocks of the DM's page

/**
 * Put every hero's own numbers in their row. Called before each draw, on the
 * DM's screen and on a phone, so a fight saved before heroes were linked, a
 * new maximum or a potion drunk on the couch all show without anyone asking.
 *
 * A hero deleted mid-fight keeps the last numbers seen. The row is then the
 * only place they exist, and the DM can still play it or take it out.
 */
export function followHeroes(characters, sources, monsters = blocks) {
  saved = new Set((characters || []).map((ch) => ch.id));
  rules = sources;
  blocks = monsters;
  for (const c of state.combatants) Object.assign(c, savedNumbers(c, characters, sources));
}

/** What a hero's record says of their row, or nothing for anybody else. */
export function savedNumbers(c, characters, sources) {
  const ch = c.kind === 'pc' && (characters || []).find((x) => x.id === c.characterId);
  return ch ? heroNumbers(ch, derive(ch, sources)) : {};
}

// The Stage may have drawn, and sent, before the page had the new rule: the phones went without odds until the next step.
watch('tableRules', () => {
  if (!rules || !isShared()) return;
  followHeroes(getState().characters || [], sourcesNow());
  publish({ quiet: true });
});

export const isLinked = (c) => c.kind === 'pc' && saved.has(c.characterId);

/**
 * One blow or one healing on a hero's record. The only rule there is: the
 * sheet, the ribbon and the DM's Hit all come through here, so resistance is
 * applied once whoever pressed the button. One blow of several kinds (`parts`)
 * lands as one sum, so whoever concentrates owes one save. Returns { hero, res }.
 *
 * What the table's rules do to who is struck down is here too, so `sources` are
 * sources() of the store. `res.killed` says in a sentence that they died at once.
 * `crit`: a critical hit on who is at 0 is two failed death saves (SRD 5.2.1, "Damage at 0 Hit Points").
 */
export function strikeHero(hero, sources, delta, damageType = null, parts = null, { crit = false } = {}) {
  const d = derive(hero, sources);
  const rule = settingsOf(sources.tableRules, 'dying');
  const res = applyDamage(
    { hp: d.hp, hpMax: d.hp.max, temp: d.hp.temp, concentrating: d.concentration },
    delta,
    { name: d.name, damageType, parts, resistances: d.resistances, immunities: d.immunities },
  );
  let next = { ...hero, hp: { ...hero.hp, current: res.hp, temp: res.temp } };
  if (res.hp === 0) {
    // At nothing, concentration ends. There is no save to ask for.
    const ended = endConcentration(dropStances(next, true), 'down');
    next = ended.hero;
    res.events.push(...ended.events);
    res.concentrationDc = null;
  } else if (res.concentrationDc) next = oweSave(next, res.concentrationDc);
  const took = res.events.find((e) => e.type === 'damage_taken')?.payload;
  res.failedSave = Boolean(took && d.hp.current === 0 && took.amount > took.absorbed);
  if (res.failedSave) {
    // Hurt while down is a failed death save, and a stable hero is dying again.
    const ds = hero.deathSaves || {};
    const keep = keeps(rule) ? { keep: rule.keep } : {};
    res.failedSaves = crit ? 2 : 1;
    const failures = Math.min(3, (ds.failures || 0) + res.failedSaves);
    next.deathSaves = ds.successes >= 3 ? { successes: 0, failures: keep.keep && ds.keep ? failures : res.failedSaves, ...keep }
      : { ...keep, successes: ds.successes || 0, failures };
  }
  // Failures kept from the last time count only while the table still keeps them.
  if (!keeps(rule) && next.deathSaves?.keep) {
    const { keep, ...ds } = next.deathSaves;
    next.deathSaves = d.hp.current > 0 ? { successes: 0, failures: 0 } : ds;
  }
  if (took && res.hp === 0) {
    const real = took.amount - took.absorbed;
    const { max } = d.hp;
    // The SRD: what is left over at 0, or a blow to who is at 0 already, as great as their most hit points.
    if (isOn(sources.tableRules, 'instant-death') && max > 0 && real - Math.max(0, d.hp.current) >= max) {
      next.deathSaves = { successes: 0, failures: 3 };
      res.killed = `${d.name || 'A hero'} dies at once: ${real - Math.max(0, d.hp.current)} damage ${res.downed ? 'was left over' : 'while down'}, and ${max} is their most hit points`;
      res.toll = [{ type: 'journal', payload: { text: res.killed } }];
    } else if (res.downed && rule?.exhaustion) {
      next = setExhaustion(next, (d.exhaustion || 0) + rule.exhaustion);
      res.toll = [{ type: 'condition_gained', payload: { condition: 'Exhaustion', level: next.exhaustion } }];
      if (next.exhaustion >= 6) {
        next.deathSaves = { successes: 0, failures: 3 };
        res.killed = `${d.name || 'A hero'} dies: dropping to 0 brought the sixth level of exhaustion`;
        res.toll.push({ type: 'journal', payload: { text: res.killed } });
      }
    }
    res.events.push(...(res.toll || []));
  }
  return { hero: settleDeathSaves(next), res };
}

/** "one failed death save", or two after a critical hit. */
export const failedWords = (res) => (res.failedSaves === 2 ? 'a critical hit, two failed death saves' : 'one failed death save');

/**
 * Change a hero's record from the fight: the hero as they are when the turn
 * comes, never the row. Two quick hits wait for each other in changeRecord.
 */
async function changeHero(c, edit) {
  const next = await changeRecord('characters', { id: c.characterId }, edit, {
    async read() {
      const now = await db.get('characters', c.characterId);
      if (now) return now;
      saved.delete(c.characterId);
      throw new Error(`${c.name} has no saved sheet any more. Press again to change this fight only`);
    },
  });
  // This tab does not hear its own saves, so it is told here.
  const { characters, characterId } = getState();
  setState({
    characters: (characters || []).map((x) => (x.id === next.id ? next : x)),
    ...(characterId === next.id ? { character: next } : {}),
  });
  if (rules) followHeroes(getState().characters, rules);
  return next;
}

/**
 * Add monsters. Several of the same kind become separate combatants with
 * their own HP, because "goblin 3 is bloodied" is the whole point.
 */
export function addMonsters(monster, count = 1) {
  const rng = cryptoRng('runner');
  const group = count > 1 ? `g${nextId()}` : null;
  const legendary = rules3.legendaryUses(monster);
  const recharge = rules3.recharges(monster);
  // Counted on from those of its name who are here: two "Goblin 1" cannot be told apart.
  const same = state.combatants.map((c) => (c.name === monster.name ? 1
    : c.name?.startsWith(`${monster.name} `) ? Number(c.name.slice(monster.name.length + 1)) || 0 : 0));
  const from = Math.max(0, ...same);
  for (let i = 0; i < count; i += 1) {
    const m = instantiate(monster, i, rng);
    admit({
      id: nextId(),
      kind: 'monster',
      monsterId: monster.id,
      ...(group ? { group } : {}),
      ...(legendary ? { legendary: { max: legendary, left: legendary } } : {}),
      ...(recharge.length ? { recharge: structuredClone(recharge) } : {}),
      // Null where neither is written. A CR 0 creature may be worth 0, and that is an answer.
      xp: monster.xp || (monster.cr === 0 && monster.xp === 0 ? 0 : CR_XP[monster.cr] ?? null),
      // Number from the BASE name. instantiate() already appends an index for
      // everything past the first, so reusing its name gave "Goblin Warrior 3 3"
      // - and left the first one unnumbered while its siblings were numbered.
      name: count > 1 || from ? `${monster.name} ${from + i + 1}` : monster.name,
      side: 'enemy',
      concentrating: null,
      conSave: monster.abilities?.con?.save ?? monster.abilities?.con?.mod ?? null,
      ac: m.ac,
      hp: m.hp,
      hpMax: m.hpMax ?? m.hp,
      temp: 0,
      initMod: m.initiativeMod ?? 0,
      init: null,
      conditions: [],
      // Read from the STATBLOCK, not the instantiated combatant - instantiate()
      // does not carry defences through, so taking them from `m` silently gave
      // every monster no resistances at all.
      resistances: rules3.parseDefences(monster.resistances),
      immunities: rules3.parseDefences(monster.immunities),
      vulnerabilities: rules3.parseDefences(monster.vulnerabilities),
      stat: monster,
      notes: '',
    });
  }
}

export function addCustom({ name, ac = 12, hp = 10, initMod = 0, immunities = [] }) {
  admit({
    id: nextId(), kind: 'custom', name: name || 'Combatant',
    // An ally by default: a combatant the DM types in mid-fight is usually
    // a hireling, a summon or an NPC fighting alongside the party. Its two
    // neighbours have always emitted a side, and without one the chip read
    // "foe" while toggleSide's first tap turned undefined into 'enemy' -
    // the value already on screen - so the first tap appeared to do nothing.
    side: 'ally',
    concentrating: null,
    ac: Number(ac) || 10, hp: Number(hp) || 1, hpMax: Number(hp) || 1, temp: 0,
    initMod: Number(initMod) || 0, init: null,
    conditions: [], resistances: [], immunities, notes: '',
  });
}

export function remove(id) {
  const c = state.combatants.find((x) => x.id === id);
  // Untouched is a slip of the hand; hurt or down was part of the fight.
  if (state.started && c && (c.kind === 'pc' || c.hp < c.hpMax)) {
    state.gone.push({ side: c.side, kind: c.kind, level: c.level, xp: c.xp, hp: c.hp, name: c.name, characterId: c.characterId });
  }
  // A condition the fight was counting has nobody to count it now.
  const theirs = timedOn(state.timers.filter((t) => t.on === id));
  const did = rules3.leave(state, id, { rng: cryptoRng('turn') });
  noteStep(did);
  tellSheets([...theirs, ...timedOn(did?.ended || [])], false);
  if (state.call) {
    state.call.targets = state.call.targets.filter((x) => x !== id);
    delete state.call.answers[id];
    if (!state.call.targets.length) state.call = null;
  }
  steps = [];
}

/**
 * Roll initiative and sort.
 *
 * Ties break on the modifier, then on name, so the order is stable rather than
 * depending on insertion. A DM who re-sorts mid-fight and gets a different
 * order has lost their place.
 */
export function rollInitiative() {
  const rng = cryptoRng('init');
  if (bySides()) rules3.rollSides(state.combatants, order().ties, rng);
  for (const c of state.combatants) {
    if (c.init === null) c.init = initFor(c, rng);
  }
  rolled = new Map();   // they were for this fight
  state.heard = [];
  state.struck = [];
  state.blows = {};
  state.odds = null;
  state.near = {};
  sort();
  state.round = 1;
  state.turn = 0;
  state.started = true;
  state.fightId = `f-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  state.gone = [];
  overXp = null;
  state.notes = null;
  state.asked = [];
  state.early = rules3.earlyOf(heardAt, Date.now());
  state.casts = {};
  begun = { fight: state.fightId, saved: isShared() ? 0 : Date.now() };
  steps = [];
  stage.begun?.();
  syncFightMood();
}

/**
 * The button: a change of the rules that waited for the last fight comes
 * first, so that this one is rolled by it. The Story hears of the fight.
 */
let beginning = false;
export async function startFight() {
  if (beginning || state.started) return;
  beginning = true;
  try {
    // Where nothing waits the fight begins with the press, as it always has.
    if (rulesWait()) await waitedFor();
    rollInitiative();
    // Who was surprised rolled with that. It is over with the roll.
    await noLongerSurprised();
    const { xp, unrated, difficulty } = fightReport();
    log('encounter_start', { combatants: state.combatants.length, xp, unrated, difficulty }, { characterId: null });
  } finally { beginning = false; }
}

/** Rules the DM changed "when this fight ends", read fresh: another window may have said so, and this one not heard it. */
async function waitedFor() {
  if (!session.isDm()) return;
  try {
    const { rulesAfterFight } = await import('../../core/ruledesk.js');
    await rulesAfterFight(await activeCampaign(), null);
  } catch (err) {
    toast(`A rule that waited for the end of the fight is not changed yet: ${err.message}`, 'bad');
  }
}

/**
 * Whose phone rolled by rules older than the table's, since the last change:
 * their hero's ids. The order of the Story decides, every phone has its own clock.
 * A rule that is hidden or shown changes the stamp and has no line there: then
 * what was rolled until this screen noticed says nothing of anybody's phone.
 */
let behind = [];
let stamped = { now: undefined, last: null, from: null };
export const phonesBehind = () => behind;
export async function hearPhones() {
  if (!isShared() || !session.isDm() || !getState().tableRules) { behind = []; return false; }
  const [events, desk] = await Promise.all([query({ type: [...RULE_STAMPED, 'rule_changed'], limit: 120 }), import('../../core/ruledesk.js')]).catch(() => []);
  if (!events) return false;
  const at = (id) => events.findLastIndex((e) => e.id === id);
  const told = events.findLastIndex((e) => e.type === 'rule_changed');
  const stamp = session.current()?.rules ?? null;
  const quiet = stamped.now !== undefined && stamped.now !== stamp && told <= at(stamped.last);
  const last = events.at(-1)?.id ?? null;
  stamped = { now: stamp, last, from: quiet ? last : stamped.from };
  const now = desk.whoseIsBehind(events.slice(Math.max(told, stamped.from ? at(stamped.from) : -1) + 1), stamp);
  const changed = now.join() !== behind.join();
  behind = now;
  return changed;
}

/**
 * The fight as the record will remember it. It is over when the DM says so,
 * not when the numbers do: with foes still up it "ended", and how many were
 * standing is said rather than guessed at.
 */
export function fightReport() {
  const all = [...state.combatants, ...state.gone];
  const foes = all.filter((c) => c.side === 'enemy');
  const party = all.filter((c) => c.kind === 'pc');
  const isDown = isBeaten;
  const standing = state.combatants.filter((c) => c.side === 'enemy' && !isDown(c)).length;
  const defeated = foes.filter(isDown).length;
  let outcome = 'ended';
  if (defeated && !standing) outcome = 'won';
  else if (party.length && party.every(isDown)) outcome = 'lost';
  const xp = foes.reduce((n, c) => n + (c.xp || 0), 0);
  return {
    outcome,
    rounds: state.round,
    standing,
    defeated,
    down: party.filter(isDown).length,
    xp,
    // Foes typed in by hand have no challenge rating, so the answer is a floor.
    unrated: foes.filter((c) => c.xp == null).length,
    difficulty: fightDifficulty(xp, party.map((c) => c.level).filter(Boolean)),
  };
}

/**
 * What the fight is worth, from the XP of the foes that were beaten: { earned,
 * heroes, each, up, more, none }. `up` foes are not beaten and hold `more`;
 * `none` are the names of those with no XP written. Null when no foe was in it.
 */
export function fightXp() {
  const all = [...state.combatants, ...state.gone];
  const foes = all.filter((c) => c.side === 'enemy' && c.kind !== 'pc');
  if (!foes.length) return null;
  const sum = (some) => some.reduce((n, c) => n + (c.xp || 0), 0);
  const [beaten, up] = [foes.filter(isBeaten), foes.filter((c) => !isBeaten(c))];
  // Taken out and put back in, a hero is there twice and shares once.
  const heroes = new Set(all.filter((c) => c.kind === 'pc').map((c) => c.characterId || c.name || c)).size;
  const earned = sum(beaten);
  return { earned, heroes, each: heroes ? Math.floor(earned / heroes) : null, up: up.length, more: sum(up),
    none: [...new Set(foes.filter((c) => c.xp == null).map((c) => c.name || 'a foe'))] };
}

/** The XP of the last fight, on the DM's screen until the next one begins. The Story keeps it. */
let overXp = null;

/** The same in words, for the DM alone: runnerPanel draws it on no player's screen. */
function xpLines(got, title) {
  const n = (x) => x.toLocaleString();
  const lines = [`${title}: ${n(got.earned)} XP${got.each === null ? '' : got.heroes === 1 ? ' for the one hero in it' : `, ${n(got.each)} for each of the ${got.heroes} heroes`}.`];
  if (got.up) lines.push(`${got.up} not beaten and not counted${got.more ? `, worth ${n(got.more)} XP more` : ''}.`);
  if (got.none.length) lines.push(`No XP is written for ${inWords(got.none)}, so that is not counted.`);
  return el('div', { class: 'fight-xp', 'data-xp': '', role: 'status' }, el('p', {}, el('strong', {}, lines[0])),
    el('p', { class: 'muted fine' }, [...lines.slice(1), 'Only you see this.'].join(' ')));
}

/** Over: write down how it went, then clear it here and on every phone. */
export function endFight() {
  if (state.started) {
    overXp = fightXp();
    const report = { ...fightReport(), ...(overXp && { earned: overXp.earned, heroes: overXp.heroes }) };
    if (report.outcome === 'won') sfx.play('fight-won');
    log('encounter_end', report, { characterId: null }).catch(() => {
      toast('How the fight ended could not be saved to the Story', 'bad');
    });
    // Rounds pass after a fight too, and nobody counts them any more.
    const over = timedOn(state.timers);
    if (over.length) toast(`Over with the fight: ${over.map(([t, c]) => `${t.name} on ${c.name}`).join(', ')}`, 'ok');
    tellSheets(over, false);
  }
  return Promise.resolve(clearShared()).then(async (out) => { await waitedFor(); return out; });
}

export function sort() { rules3.sortOrder(state.combatants, order()?.ties); }

/** One place earlier (-1) or later (+1) in the order. The marker stays on whoever is up. */
export function moveInOrder(id, by) {
  let moved = false;
  keepTurn(() => { moved = rules3.moveInOrder(state.combatants, id, by); });
  return moved;
}

/**
 * The stage. What draws it and moves people on it is lanes.js, which no phone has, and which says here what it
 * wants to be told: begun() as initiative is rolled, heard(events) when the players' rolls come in.
 */
export const stage = {};
/** Take places from rows that core/arena.js answered. The rows of the fight stay the objects they are. */
export function placeRows(next) {
  next.forEach((n, i) => {
    const c = state.combatants[i];
    if (!c || c === n || c.id !== n.id || !(arena.isPlaced(n) || grid.isPlaced(n))) return;
    Object.assign(c, { ...(arena.isPlaced(n) ? { at: n.at } : {}), ...(grid.isPlaced(n) ? { sq: n.sq, up: Number(n.up) || 0 } : {}), on: Array.isArray(n.on) ? n.on : [], walked: Number(n.walked) || 0 });
  });
}

// The last turns, so that each Back takes one of them back as it was.
let steps = [];
/** The lines of the stage moved: Back still takes a turn back, and leaves everybody where they stand. */
export function forgetPlaces() { steps = steps.map((s) => ({ ...s, places: null })); }
const STEPS_KEPT = 20;
const placeKey = () => `${state.fightId}|${state.round}|${upId()}|${state.combatants.length}`;
const nameOf = (id) => state.combatants.find((c) => c.id === id)?.name || null;
const upId = () => (state.started ? state.combatants[state.turn]?.id ?? null : null);

/** What the top of the fight says about the turn that just began. */
function noteStep(did) {
  const { [did?.to.id]: waited, ...next } = state.notes?.next || {};
  const due = did?.from ? dueNow(did.from, did.ended) : [];
  noted(did ? rules3.stepLines(did, nameOf, stillFrom) : [], did ? waited : state.notes?.id === upId() ? state.notes?.kept : '', next,
    [...(state.notes?.again || []).filter((x) => find(x.on) && !due.some((y) => y.id === x.id)), ...due]);     // one nobody asked waits as one
}
/** What says on an effect that its bearer saves again as their turn ends. Three saves in a row are the DM's to count. */
const SAVES_AGAIN = /\bsave again at the end of each of your turns\b|\bwhen you fail the save at the end of your turn\b/i;
const effectsOn = (c) => (isLinked(c) ? (getState().characters || []).find((x) => x.id === c.characterId)?.effects : lain(c)) || [];
/** The saves due as the turn of `c` ends: those of the timers, and those of what was laid on them. */
const dueNow = (c, ended) => [...rules3.savesDueAgain(state, c.id, ended),
  ...effectsOn(c).filter((e) => !e.over && e.key !== 'contagion' && SAVES_AGAIN.test(e.says || ''))
    .map((e) => ({ id: `fx|${e.id}|${c.id}`, on: c.id, label: e.name, effect: e.id }))];
/** The saves that are due again and not asked yet: [{ id, on, label, ability, dc, timers, next } or { id, on, label, effect, of }], `of` being the effect. */
export function savesAgain() {
  return (state.notes?.again || []).flatMap((x) => {
    const c = find(x.on);
    if (!c || (c.kind !== 'pc' && Number(c.hp) <= 0) || state.call?.again?.id === x.id) return [];
    if (x.effect) { const of = effectsOn(c).find((e) => e.id === x.effect && !e.over); return of ? [{ ...x, of }] : []; }
    return x.next || state.timers.some((t) => x.timers.includes(t.id) && !isLeftover(t)) ? [x] : [];
  });
}
/** That one is asked and answered, or the DM lets it be. */
export function dropAgain(id) {
  const { again = [], lines = [], kept, next } = state.notes || {};
  if (again.some((x) => x.id === id)) noted(lines.filter((x) => x !== kept), kept, next, again.filter((x) => x.id !== id));
}
/** They made it: what they saved against is over. */
async function endAgain(x) {
  for (const id of x.timers || []) await endEffect(id); // eslint-disable-line no-await-in-loop
  if (!x.effect) return;
  const c = find(x.on);
  if (isShared()) await publish({ quiet: true });
  await hand({ do: 'end', on: isLinked(c) ? { hero: c.characterId } : { row: c.id }, effect: x.effect }, ownRows());
  if (isShared()) await hearFight();
}
/** `kept` is the DM's line for the turn it is, and `next` those that wait: who -> line. Kept apart, so that Back finds it.
 *  `again` are the saves due as somebody's turn ended: savesAgain(). */
function noted(lines, kept, next = {}, again = state.notes?.again || []) {
  state.notes = lines.length || kept || Object.keys(next).length || again.length
    ? { round: state.round, id: upId(), lines: [...lines, ...(kept ? [kept] : [])], next, ...(kept ? { kept } : {}), ...(again.length ? { again } : {}) } : null;
}

/**
 * What the DM kept for somebody's turn: said with the other notes of that turn, now or when it comes, and gone
 * after it. One line for a turn: a newer one takes its place. The notes are the DM's alone (redact_fight in
 * tools/table.py). Answers 'now', 'then', '' when that fight or they are gone, or null when the fight could not be read,
 * which the DM is told.
 */
export async function noteFor(fightId, id, line) {
  let said = '';
  // Another window may save first. Then the line goes on that fight, where it can be another turn.
  const read = await bringToFight(() => {
    said = '';
    if (!state.started || state.fightId !== fightId || !find(id)) return;
    const { lines = [], next = {}, kept } = state.notes || {};
    said = upId() === id ? 'now' : 'then';
    const plain = lines.filter((x) => x !== kept);
    if (said === 'now') noted(plain, line, next); else noted(plain, kept, { ...next, [id]: line });
  });
  return read ? said : null;
}

/** What else keeps that condition on them: "Venom", or nothing. */
function stillFrom(t) {
  const c = find(t.on);
  const hero = c?.characterId && (getState().characters || []).find((x) => x.id === c.characterId);
  return inWords(bringing((hero ? hero.effects : state.effects?.[t.on]) || [], t.name).map((e) => e.name)) || null;
}

/** The conditions among these effects that are on a hero's sheet: [timer, row]. */
const timedOn = (timers) => timers.filter((t) => t.cond)
  .map((t) => [t, state.combatants.find((c) => c.id === t.on)])
  .filter(([, c]) => c && isLinked(c));

/**
 * Tell the sheets what the turns did. One after another: Back pressed right
 * after Next must reach the sheet after it as well.
 */
let telling = Promise.resolve();
let tellings = 0;
/** What a failed save puts on heroes, while their sheets are being saved: `row|condition`. Its end is counted already. */
const coming = new Set();
let landed = Promise.resolve();
function tellSheets(pairs, on) {
  tellings += 1;
  telling = telling.then(() => pairs.length && landed).then(async () => {
    for (const [t, c] of pairs) {
      // eslint-disable-next-line no-await-in-loop
      try { await heroCondition(c, t.name, on); } catch (err) {
        toast(`${t.name} ${on ? 'is back' : 'ended'} on ${c.name}, and their sheet could not be told: ${err.message || err}`, 'bad');
      }
    }
  }).finally(() => { tellings -= 1; });
  return telling;
}

/**
 * Next turn: the one loop in core/fight.js. Answers what it did, and what it
 * ended is already off the rows. A hero's conditions are on their sheet, so
 * `ended` is also what the caller takes off there: see turn().
 */
export function nextTurn() {
  if (!state.combatants.length) return null;
  // A condition a player took off on their own sheet is over. Left here, its end
  // would take off the next one like it.
  if (!tellings) rules3.dropTimers(state, isLeftover);
  const { kept, again = [] } = state.notes || {};
  const places = arena.isOn(state) ? grid.placesOf(state.combatants) : null;
  const did = rules3.step(state, { rng: cryptoRng('turn') });
  if (!did) return null;
  noteStep(did);
  // Whoever is up has all their feet again.
  const up = arena.isOn(state) && state.combatants[state.turn];
  if (up && grid.rulesOf(state).isPlaced(up)) { up.walked = 0; stage.turned?.(up); }
  steps = [...steps, { at: placeKey(), undo: did.undo, kept, again, places }].slice(-STEPS_KEPT);
  return did;
}

/** Does this count the end of a condition their sheet does not have any more? */
export function isLeftover(t) {
  const c = t.cond && find(t.on);
  return Boolean(c && isLinked(c) && !c.conditions.includes(t.name) && !coming.has(`${t.on}|${t.name}`));
}

/**
 * Back. It takes back the turns this screen took, one a press, and answers the
 * effects that are on again. Before those it moves the marker and nothing else.
 * What the DM kept for the turn that is left waits for it again, and what was
 * kept for the one before stands there again.
 */
export function prevTurn() {
  if (!state.combatants.length) return null;
  const { kept, next } = state.notes || {};
  const waits = kept ? { ...next, [upId()]: kept } : next;
  const last = steps.pop();
  const left = `${state.round}|${upId()}`;
  if (last?.at === placeKey()) {
    const back = rules3.stepBack(state, last.undo);
    if (last.places && arena.isOn(state)) {
      placeRows(grid.putBack(state.combatants, last.places));
      // The moves of the turn that is taken back are gone with it: there is nothing of them left to undo.
      // So are the strikes in passing those walks gave, and its Dash.
      if (state.arenaDm) {
        const stays = (list) => (list || []).filter((x) => x.turn !== left);
        const { offers, grants, dash, burns } = state.arenaDm;
        state.arenaDm = { ...state.arenaDm, moves: [], offers: stays(offers), ...(burns ? { burns: stays(burns) } : {}), grants: stays(grants), dash: dash?.turn === left ? null : dash || null };
      }
    }
    noted([], last.kept, waits, last.again);
    return { back };
  }
  steps = [];
  const at = placeKey();
  rules3.markerBack(state);
  // Before the first turn there is none to go back to: the line stays where it is.
  if (placeKey() === at) noted([], kept, next); else noted([], '', waits);
  return { back: [] };
}

/**
 * Next (+1) or Back (-1) from a button: the step, and then what it means for
 * the heroes, whose conditions are on their own sheets.
 */
export async function turn(by = 1) {
  const did = by > 0 ? nextTurn() : prevTurn();
  await tellSheets(timedOn((by > 0 ? did?.ended : did?.back) || []), by < 0);
  if (by > 0) await readyEnds(state.combatants[state.turn]);
  return did;
}

/* ---------- what a hero has ready (core/ready.js) ---------- */

/** Everybody in this fight with something ready: [{ c, r }]. */
export const readied = (characters) => state.combatants.filter(isLinked).map((c) => ({ c, r: readiedIn(heroOf(c, characters), state) })).filter((x) => x.r);

/** Their next turn has begun: it did not happen, and is over. */
async function readyEnds(c) {
  if (!c || !isLinked(c) || !heroOf(c, getState().characters)?.readied) return;
  let events = [];
  await changeHero(c, (hero) => { const out = readyOver(hero); events = out.events; return out.hero; });
  await tellEnds(c, events);
}

/** It happens now: their Reaction is spent, and their own screen has the press. */
export async function readyGoes(c, r) {
  setReacted(c.id, true);
  await changeHero(c, (hero) => (hero.readied ? { ...hero, readied: { ...hero.readied, now: true } } : hero));
  await logAfter('ready_goes', { who: c.name, what: r.what }, { characterId: c.characterId });
}

/**
 * Apply damage (negative) or healing (positive) to one combatant.
 *
 * Routed through the engine so temporary HP is spent first and resistance is
 * halved - by hand, both are routinely missed.
 */
export function applyTo(id, delta, damageType = null, parts = null) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return null;
  const has = counted(c, lain(c));
  const res = applyDamage(
    // concentrating rides along: the engine already computes the save DC
    // (max of 10 and half the raw damage), and the runner stripping this
    // field was the one reason the shared fight never asked for the save.
    { hp: { current: c.hp }, hpMax: c.hpMax, temp: c.temp,
      concentrating: c.concentrating },
    delta,
    { name: c.name, damageType, parts,
      resistances: has.resistances, immunities: has.immunities,
      vulnerabilities: c.vulnerabilities },
  );
  c.hp = res.hp;
  c.temp = res.temp;
  // At 0 HP concentration simply ENDS - there is no save to ask for. The
  // model enforces the rule so every screen inherits it; without this, the
  // save toast fired and was instantly overwritten by "is down".
  if (res.downed && c.concentrating) {
    res.events.push(...endConcentration(asHolder(c), 'down').events);
    Object.assign(c, fromHolder({}));
  } else if (res.concentrationDc) Object.assign(c, fromHolder(oweSave(asHolder(c), res.concentrationDc)));
  return outcome(res, delta);
}

/** What the screen and the Story need to know about one press of Hit or Heal. */
/* System shock: a blow of half a hero's hit points offers the DM a save. It is this screen's alone. */
let shocks = [];
export const shocksWaiting = () => shocks.filter((x) => x.fight === state.fightId && find(x.on)?.hp > 0);
export function dropShock(id) { shocks = shocks.filter((x) => x.id !== id); }
function shockFrom(c, amount) {
  const rule = settingsOf(getState().tableRules, 'system-shock');
  if (!rule?.on || !(amount > 0) || amount * 2 < c.hpMax) return;
  shocks = [...shocks, { id: nextId(), on: c.id, name: c.name, amount, dc: rule.dc, fight: state.fightId }];
}

/* Moments that a rule's table is rolled at: a natural 1, a great wound, a spell that may run wild. They wait on
   this screen alone, and nothing is rolled before the DM presses. What a table is: core/ruletables.js. */
let moments = [];
const momentsSeen = new Set();
const tableRules = () => getState().tableRules;
const fumbleRule = () => settingsOf(tableRules(), 'fumbles');
function moment(rule, c, why, id = nextId()) {
  if (!c || momentsSeen.has(id)) return;
  // One blow that is critical and fells is one wound.
  const had = moments.find((m) => m.rule === rule && m.on === c.id && m.fight === state.fightId);
  if (had && rule === 'lingering-injuries') { had.why = why; return; }
  momentsSeen.add(id);
  moments = [...moments, { id, rule, on: c.id, name: c.name, why, fight: state.fightId }];
}
export const momentsWaiting = () => moments.filter((m) => m.fight === state.fightId && state.started && find(m.on) && tableRules()?.get(m.rule)?.state.on);
export function dropMoment(id) { moments = moments.filter((m) => m.id !== id); }
const wound = () => { const r = settingsOf(tableRules(), 'lingering-injuries'); return r?.on ? r : null; };
/** A hero fell to 0 by something this screen landed. */
function fellHere(c) { if (isLinked(c) && wound()?.down) moment('lingering-injuries', c, 'fell to 0 hit points'); }
/** A foe's critical hit landed on them. */
export function critLanded(c) { if (c && isLinked(c) && wound()?.crit) moment('lingering-injuries', c, find(c.id)?.hp > 0 ? 'took a critical hit' : 'fell to a critical hit'); }
/** A foe rolled a natural 1 here. */
export function foeFumbled(c, what) {
  const r = fumbleRule();
  if (r?.on && r.who !== 'heroes') moment('fumbles', c, `rolled a natural 1 with ${what}`);
}
/** The same number for the same line on every screen, so two of the DM's agree about it: 0 to 19. */
const luckOf = (id) => [...String(id)].reduce((n, ch) => (n * 31 + ch.charCodeAt(0)) % 1000003, 7) % 20;
const SURGES = { one: 1, five: 5, each: 20, never: 0 };
/** What the heroes' own lines bring: a natural 1, and a spell from a slot. */
function momentsIn(events) {
  if (!state.started || !state.fightId) return;
  const [fumbles, wild, gamble] = [fumbleRule(), settingsOf(tableRules(), 'wild-magic'), settingsOf(tableRules(), 'gamble-on-a-spell')];
  if (![fumbles, wild, gamble].some((r) => r?.on)) return;
  const back = rules3.takenBack(events);
  for (const ev of events || []) {
    if (ev.fightId !== state.fightId || typeof ev.id !== 'string' || !(Date.parse(ev.ts) >= openedAt - 60000)) continue;
    const c = ev.characterId && state.combatants.find((x) => x.characterId === ev.characterId);
    if (!c) continue;
    if (ev.type === 'fumble' && fumbles?.on && fumbles.who !== 'foes') moment('fumbles', c, `rolled a natural 1${ev.payload?.on ? ` with ${String(ev.payload.on).slice(0, 60)}` : ''}`, `fumbles ${ev.id}`);
    if (ev.type !== 'spell_cast' || !(ev.payload?.level > 0) || ev.payload.ritual || back(ev)) continue;
    const cast = `cast ${String(ev.payload.spell || 'a spell').slice(0, 60)}`;
    if (wild?.on && luckOf(ev.id) < SURGES[wild.chance]) moment('wild-magic', c, `${cast}, and it surges`, `wild ${ev.id}`);
    if (gamble?.on) moment('gamble-on-a-spell', c, cast, `gamble ${ev.id}`);
  }
}

function outcome(res, delta) {
  const landed = res.events.find((e) => e.type === 'damage_taken');
  return {
    landed: landed ? landed.payload.amount : Math.abs(delta),
    mitigation: landed?.payload.mitigation || null,
    downed: res.downed,
    failedSave: Boolean(res.failedSave),
    failedSaves: res.failedSaves || 0,
    killed: res.killed || null,
    toll: res.toll || [],
    shocks: !res.killed && res.hp > 0 && landed ? landed.payload.amount : 0,
    ended: res.events.find((e) => e.type === 'concentration_broken') || null,
    concentrationDc: res.downed ? null : (res.concentrationDc || null),
  };
}

/**
 * One blow or one healing on anybody in the fight: saved, said and written in
 * the Story. Hit and Heal, the bar, a monster's attack and a save for many
 * all come through here. `quiet` leaves the saying to the caller, who has
 * several to say at once. `parts` is one blow of several kinds of damage. `from`
 * is the hero it counts for when that is known, and not whoever's turn it is. `crit`
 * is a critical hit, whose dice are in the number already.
 */
export async function blow(id, delta, type = null, { quiet = false, parts = null, from, crit = false } = {}) {
  const c = find(id);
  if (!c || !delta) return null;
  // Read before the save: by the time it lands the turn may have moved on.
  const by = from === undefined ? creditedHero() : from;
  const linked = isLinked(c);
  const res = linked ? await applyToHero(id, delta, type, parts, { crit }) : applyTo(id, delta, type, parts);
  if (!quiet) {
    if (res?.mitigation) {
      toast(`${c.name} is ${res.mitigation.replace('+', ' and ')} — took ${res.landed}`, 'ok');
    }
    if (res?.concentrationDc) {
      toast(`${c.name} must make a DC ${res.concentrationDc} Constitution `
        + `save or lose ${c.concentrating}`, 'warn');
    }
    if (res?.killed) toast(res.killed, 'bad');
    else if (res?.downed) toast(`${c.name} is down`, 'bad');
    else if (res?.failedSave) toast(`${c.name} was already down: ${failedWords(res)}`, 'bad');
    sfx.play(delta < 0 ? sfx.hitOf(parts || type) : 'heal');
  }
  // Whose it was. A blow to the party is damage TAKEN, by that hero. One to
  // a foe is dealt by the hero whose turn it is, or by whoever the DM named;
  // on a foe's turn it is nobody's. Healing a foe is nobody's either.
  const ours = c.side !== 'enemy';
  const who = { characterId: ours ? c.characterId || null : delta < 0 ? by : null };
  // `via: stage` marks the DM's own score, which replaces what the players
  // logged of the same blows (damage() in events.js), so a named blow still
  // counts once. A linked hero has one set of hit points, so a hit here and
  // a hit on their phone are two blows and both count.
  log(delta > 0 ? 'healed' : ours ? 'damage_taken' : 'damage_dealt',
    { target: c.name, amount: res?.landed ?? Math.abs(delta), via: linked ? 'dm' : 'stage' }, who);
  if (res?.ended) tellEnds(c, [res.ended]);
  if (res?.toll?.length) tellEnds(c, res.toll);
  if (linked && res) shockFrom(c, res.shocks);
  if (res?.downed) fellHere(c);
  if (res?.downed) log(ours ? 'downed' : 'kill', { name: c.name, target: c.name }, who);
  return res;
}

/** applyTo() for a hero with a record: resolves once the record is saved. */
export async function applyToHero(id, delta, damageType = null, parts = null, { crit = false } = {}) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return null;
  let res = null;
  await changeHero(c, (hero) => {
    const out = strikeHero(hero, rules, delta, damageType, parts, { crit });
    res = out.res;
    return out.hero;
  });
  return outcome(res, delta);
}

/* ---------- what a place does, in a fight or out of one ---------- */

const inFight = (to) => state.combatants.find((c) => (to.row ? c.id === to.row : c.characterId === to.hero)) || null;
/** A hero of the table who is in no fight, as the functions above read a row. */
function awayHero(id) {
  const hero = (getState().characters || []).find((h) => h.id === id);
  if (!hero) throw new Error('That hero is not at this table.');
  return { kind: 'pc', characterId: id, name: hero.name || 'Unnamed' };
}

/** `parts` of harm to somebody, { hero } or { row }: a trap, a fall, a poison. It is nobody's blow. Resolves to how much landed. */
export async function hurt(to, parts) {
  const total = parts.reduce((n, p) => n + p.amount, 0);
  if (!total) return 0;
  const c = inFight(to);
  if (c) return (await blow(c.id, -total, null, { parts, from: null }))?.landed ?? total;
  if (!to.hero) throw new Error('They are not in the fight any more.');
  const who = awayHero(to.hero);
  let out = null;
  await changeHero(who, (hero) => {
    const struck = strikeHero(hero, sourcesNow(), -total, null, parts);
    out = outcome(struck.res, -total);
    return struck.hero;
  });
  sfx.play(sfx.hitOf(parts));
  if (out.killed) toast(out.killed, 'bad');
  else if (out.downed) toast(`${who.name} is down`, 'bad');
  else if (out.concentrationDc) toast(`${who.name} must make a DC ${out.concentrationDc} Constitution save to keep their concentration`, 'warn');
  await logAfter('damage_taken', { target: who.name, amount: out.landed, via: 'dm' }, { characterId: to.hero });
  await tellEnds(who, [...(out.ended ? [out.ended] : []), ...out.toll]);
  if (out.downed) await logAfter('downed', { name: who.name, target: who.name }, { characterId: to.hero });
  return out.landed;
}

/** Healing for a hero in the fight or out of it, which is nobody's spell. */
export async function mend(hero, amount) {
  const c = inFight({ hero });
  if (c) { await blow(c.id, amount, null, { from: null }); return; }
  const who = awayHero(hero);
  await changeHero(who, (h) => strikeHero(h, sourcesNow(), amount).hero);
  sfx.play('heal');
  await logAfter('healed', { target: who.name, amount, via: 'dm' }, { characterId: hero });
}
/** Temporary hit points for a hero in the fight or out of it: the higher number stays, and 0 takes them away. */
export const tempHero = (hero, amount) => giveTemp(inFight({ hero }) || awayHero(hero), amount);
/** One condition on a hero or off it, in the fight or out of it. */
export async function markHero(hero, condition, on) {
  const c = inFight({ hero });
  if (c) await setHeroCondition(c.id, condition, on); else await heroCondition(awayHero(hero), condition, on);
}

/** So many levels of Exhaustion more or less, for a hero in the fight or out of it. Resolves to the level they have. */
export const tireHero = (hero, by) => tire(inFight({ hero }) || awayHero(hero), by);

/**
 * Knocked out and not killed: 1 hit point and Unconscious. Whoever is spared
 * counts as beaten (isBeaten()) until they are up again.
 */
export async function knockOut(id) {
  const c = find(id);
  if (!c || c.hp > 0) return false;
  if (isLinked(c)) {
    await changeHero(c, (hero) => conditioned({ ...hero, hp: { ...hero.hp, current: 1 }, ...(hero.deathSaves ? { deathSaves: upAgain(hero.deathSaves) } : {}) }, 'Unconscious', true).hero);
    await log('condition_gained', { condition: 'Unconscious' }, { characterId: c.characterId });
    return true;
  }
  c.hp = 1;
  c.spared = true;
  if (!c.conditions.includes('Unconscious')) toggleCondition(id, 'Unconscious');
  return true;
}
/** Out of the fight: at nothing, or knocked out and not up again. */
const isBeaten = (c) => (c.hp ?? 0) <= 0 || (c.spared === true && (c.conditions || []).includes('Unconscious'));

/** A hero with that condition, or without it: { hero, moved, ended }. Nothing is saved. */
function conditioned(hero, condition, on) {
  const had = (hero.conditions || []).filter((x) => x !== condition);
  const moved = on !== (hero.conditions || []).includes(condition);
  const out = conditionEnds(moved ? { ...hero, conditions: on ? [...had, condition] : had } : hero, moved && on && condition);
  return { hero: out.hero, moved, ended: out.events };
}

/** Give or take one condition on the sheet of a row. */
async function heroCondition(c, condition, on) {
  let moved = false;
  let ended = [];
  await changeHero(c, (hero) => {
    const out = conditioned(hero, condition, on);
    ({ moved, ended } = out);
    return out.hero;
  });
  if (moved) {
    await log(on ? 'condition_gained' : 'condition_cleared', { condition },
      { characterId: c.characterId });
    await tellEnds(c, ended);
  }
}

/** The same from a button, whichever the DM saw when they pressed. */
export async function setHeroCondition(id, condition, on) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return;
  // The timers of now: one begun while the sheet is being saved is another.
  const its = on ? [] : state.timers.filter((t) => t.on === id && t.name === condition).map((t) => t.id);
  await heroCondition(c, condition, on);
  rules3.dropTimers(state, (t) => its.includes(t.id));
}

/** One level of exhaustion more or less, on the hero. Resolves to the level. */
export async function changeHeroExhaustion(id, by) {
  const c = state.combatants.find((x) => x.id === id);
  return c ? tire(c, by) : null;
}
async function tire(c, by) {
  let was = 0;
  let level = 0;
  let ended = [];
  await changeHero(c, (hero) => {
    was = derive(hero, rules || sourcesNow()).exhaustion;
    const now = conditionEnds(setExhaustion(hero, was + by), 'Exhaustion');
    level = now.hero.exhaustion;
    ended = now.events;
    return now.hero;
  });
  if (level !== was) {
    await log(level > was ? 'condition_gained' : 'condition_cleared',
      { condition: 'Exhaustion', level }, { characterId: c.characterId });
  }
  await tellEnds(c, ended);
  return level;
}

/**
 * Temporary hit points do not add up: the higher number stays. Zero takes
 * them away. Resolves to what they have now.
 */
export async function setTemp(id, amount) {
  const c = state.combatants.find((x) => x.id === id);
  return c ? giveTemp(c, amount) : null;
}
async function giveTemp(c, amount) {
  const give = (who) => (amount > 0 ? gainTemp(who, amount) : { ...who, hp: { ...who.hp, temp: 0 } });
  if (!isLinked(c) && c.id) { c.temp = give({ hp: { temp: c.temp } }).hp.temp; return c.temp; }
  const hero = await changeHero(c, give);
  return hero.hp.temp;
}

export function toggleCondition(id, condition) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return;
  c.conditions = c.conditions.includes(condition)
    ? c.conditions.filter((x) => x !== condition)
    : [...c.conditions, condition];
  if (c.conditions.includes(condition)) Object.assign(c, fromHolder(conditionEnds(asHolder(c), condition).hero));
  else rules3.dropTimers(state, (t) => t.on === id && t.name === condition);
}

/* ---------- what the fight keeps beside hit points ---------- */

const find = (id) => state.combatants.find((x) => x.id === id) || null;

/**
 * An effect with an end, on one of them. A condition is put on them as well,
 * on the sheet when they have one; anything else ("Bless", "Dodging") is a
 * name with a timer. `ends` is { at, whose, turns }; none is until removed.
 * `again` is the save that ends it before that: addTimer() in core/fight.js.
 */
export async function addEffect(id, name, ends = null, again = null) {
  const c = find(id);
  const said = String(name || '').trim();
  if (!c || !said) return;
  // "stunned" is Stunned, with all it does.
  const what = (CONDITIONS || []).find((x) => x.toLowerCase() === said.toLowerCase()) || said;
  if (what === 'Exhaustion' && isLinked(c)) { await changeHeroExhaustion(id, 1); return; }
  const cond = (CONDITIONS || []).includes(what) && what !== 'Exhaustion';
  // A hero may have it from an effect already. By hand it is a second one, on
  // their sheet, that stays when the effect goes.
  if (cond && isLinked(c)) await setHeroCondition(id, what, true);
  else if (cond && !c.conditions.includes(what)) toggleCondition(id, what);
  timed(id, what, cond, ends, again);
}

/** When an effect ends, in the fight. A condition with no end and no save that ends it needs no timer. */
function timed(id, what, cond, ends, again = null) {
  if (ends) {
    // "The end of their next turn", said while they are up, is not the end
    // of this one: that end is counted and passed.
    const up = state.started && state.combatants[state.turn]?.id === ends.whose;
    rules3.addTimer(state, { on: id, name: what, cond, again, ...ends,
      turns: (Number(ends.turns) || 1) + (up && ends.at === 'end' ? 1 : 0) });
  }
  else if (!cond || again) rules3.addTimer(state, { on: id, name: what, cond, again, at: 'never' });
}

/** Take an effect away now. A condition goes with it. */
export async function endEffect(timerId) {
  const t = state.timers.find((x) => x.id === timerId);
  if (!t) return;
  const c = find(t.on);
  rules3.dropTimers(state, (x) => x.id === timerId);
  if (!t.cond || !c?.conditions.includes(t.name)) return;
  if (isLinked(c)) await setHeroCondition(c.id, t.name, false); else toggleCondition(c.id, t.name);
}

/** What the players are shown a foe is about to do. Nothing takes it away. */
export function setTell(id, text) {
  const c = find(id);
  if (!c) return;
  const said = String(text || '').trim().slice(0, 80);
  if (said) c.tell = said; else delete c.tell;
}

/** The DM's own note on one of them. No player is sent it: redact_encounter in tools/table.py. No button of a row has it, so it draws the list again itself. */
export function setNote(id, text) {
  const c = find(id);
  if (!c) return;
  const said = String(text || '').trim().slice(0, 400);
  if (said) c.dmNote = said; else delete c.dmNote;
  redrawFight();
}

/** Spend a legendary action (-1) or give one back (+1). */
export function useLegendary(id, by = -1) {
  const c = find(id);
  if (!c?.legendary) return;
  c.legendary = { ...c.legendary, left: Math.max(0, Math.min(c.legendary.max, c.legendary.left + by)) };
}

/** It breathed, or the DM says it has its breath back. */
export function setRecharge(id, name, ready) {
  const c = find(id);
  if (c?.recharge) c.recharge = c.recharge.map((r) => (r.name === name ? { ...r, ready: Boolean(ready) } : r));
}

/**
 * It used one of what it has only so often a day (+1), or the DM gives one back
 * (-1). `used` on the row is how many are gone. In its lair it may have one more
 * than the day gives, and then that is below nothing. No player is sent it.
 */
export function useUp(id, { key, max, lair = 0 }, by = 1) {
  const c = find(id);
  if (!c) return;
  const n = Math.max(-lair, Math.min(max, (c.used?.[key] || 0) + by));
  c.used = { ...c.used, [key]: n };
}

/** An attack the DM writes for one that came with none. It is a stat block of its own from then on, and no player is sent it. */
export function writeAttack(id, { name, bonus, dice, type, far }) {
  const c = find(id);
  if (!c || c.kind === 'pc') return;
  const made = rules3.strike(name, bonus, Math.round(average(dice)), dice.replace(/([+-])/, ' $1 '), title(type), far ? 'range 80/320 ft.' : 'reach 5 ft.');
  made.text = made.text.replace('+-', '-');
  const was = c.stat || { id: `own-${id}`, name: c.name, speed: '30 ft.', actions: [], bonusActions: [], reactions: [], legendaryActions: [], traits: [] };
  c.stat = { ...was, written: true, actions: [...(was.actions || []).filter((a) => a.name !== name), made] };
}

/** Their reaction is spent until their own turn begins. */
export function setReacted(id, on) {
  const c = find(id);
  if (!c) return;
  if (on) c.reacted = true; else delete c.reacted;
}

/* ---------- a save, asked of many ---------- */

/** What lies on a row that has no sheet, by its row. */
export const lain = (c) => state.effects?.[c.id] || null;

/** The row with what others laid on it counted. A hero's numbers have it already. */
export function nowOf(c) {
  if (c.kind === 'pc') return c;
  const { ac, conditions, resistances, immunities } = counted(c, lain(c));
  return { ...c, ac, conditions, resistances, immunities };
}

/** `own` for rollOwn(), for a row without a sheet: "save", "save:dex", "attack". */
export const ownRoll = (c, mod, ...keys) => laidOn(mod, { effects: lain(c), conditions: c.conditions }, ...keys);

/**
 * Ask. `modOf(row)` is the save bonus of one the app may roll for, or null,
 * and `edgeOf(row)` what bends their roll: foeEdge() in core/fight.js.
 */
export function openCall(spec, modOf, edgeOf = null) {
  state.call = rules3.newCall({ ...spec, naturals: byFace(getState().tableRules, 'save') });
  const { call } = state;
  rules3.rollCall(call, state.combatants, modOf, cryptoRng('save'), edgeOf && ((c) => edgeOf(c, call)), lain);
  return call;
}

export function closeCall() { state.call = null; }

/** The DM says how one of them did, or turns their answer over. */
export function decideCall(id, pass) { if (state.call) rules3.decideCall(state.call, id, pass); }

/** It failed, and its Legendary Resistance (`use`) makes that a success. Turned over again, the use is back. */
export function resistCall(id, use, on = true) {
  const a = state.call?.answers[id];
  if (!a || Boolean(a.resisted) === on) return;
  useUp(id, use, on ? 1 : -1);
  const { resisted, why, ...was } = a;
  state.call.answers[id] = on ? { ...a, pass: true, resisted: true, why: [why, 'Legendary Resistance'].filter(Boolean).join(', ') }
    : { ...was, pass: false, ...(why && why !== 'Legendary Resistance' ? { why: why.replace(/, Legendary Resistance$/, '') } : {}) };
}

/** A total for one of them, rolled here or read off real dice by the DM. */
export function answerCall(id, answer) { return Boolean(state.call) && rules3.answerCall(state.call, id, answer); }

// The heroes who had what a save left them, by the id of the call: a fight read
// again from the server may still have them waiting for it.
const paid = new Map();
// The saves being applied, by id: the call while it is on its way, and null
// once the sheets are being written one by one (landOneByOne).
const applying = new Map();
// The casts whose save is landing: who has the spell is known when it has.
const landing = new Set();

/** The save on the DM's desk: the open one, or the one on its way to the table. */
export const callShown = () => [...applying.values()].find(Boolean) || state.call;

/** Is that one being applied at this moment? */
export const isApplying = () => applying.has(callShown()?.id);

/** They have had theirs: the call is about the others from here on, and the cast that asked for it is seen to. */
function outOfCall(ids) {
  if (!state.call) return;
  const targets = state.call.targets.filter((x) => !ids.includes(x));
  if (targets.length === state.call.targets.length) return;
  if (state.call.from?.event) answerCast(state.call.from.event);
  state.call = targets.length ? { ...state.call, targets } : null;
}

/**
 * Everybody who has answered takes what the save leaves them, as one press.
 * Whoever has not answered stays asked, and so does whoever's sheet could not
 * be saved. Resolves to what was done:
 * [{ id, name, pass, amount, healed, stays, downed, puts }], or to null when this
 * save is being applied already: a second press is no second blow.
 *
 * With a server it is one act: the fight, the sheets and the Story, all or
 * none (landTogether). Two windows of one DM may both press: the server takes
 * one of them, and the other does nothing. With no server there is one window,
 * and it saves one sheet after the other. `atTable` is called when the save is
 * off the desk and that begins.
 */
export async function applyCall(statOf = (c) => c.stat || null, atTable = () => {}) {
  const call = callShown();
  if (!call) return [];
  if (applying.has(call.id)) return null;
  const { event } = call.from || {};
  const settled = rules3.settleCall(call, state.combatants, { statOf, rng: cryptoRng('save'), lain });
  if (!settled.length) return [];
  applying.set(call.id, call);
  landing.add(event);
  try {
    const { done, spell } = db.mode === 'server' ? await landTogether(call, settled.map((d) => d.id), statOf)
      : { done: await landOneByOne(call, settled, atTable, statOf), spell: null };
    if (call.lays) await (spell ? spellLanded(call, done, spell, statOf) : layFailed(call, done, statOf));
    if (call.again && done.length) {
      dropAgain(call.again.id);
      for (const d of done.filter((x) => x.pass)) {
        try {
          await endAgain(call.again);                     // eslint-disable-line no-await-in-loop
          d.ends = call.again.label;
        } catch (err) { toast(`${call.again.label} could not be taken off ${d.name}, take it off by hand: ${err.message || err}`, 'bad'); }
      }
    }
    return done;
  } finally { applying.delete(call.id); landing.delete(event); }
}

const ELSEWHERE = 'The fight was changed in another window and is shown as it is now. Nothing was applied from here.';
// The act of a save, by the save's id, until it is known what became of it. Pressed again it is the same act, and nobody is hurt twice.
const acts = new Map();

/** The conditions of a failed save for one with a sheet: { got, never }, by name. */
function barred(c, names, statOf) {
  const never = cannotHave(c, statOf(c));
  return { got: names.filter((n) => !never.includes(n.toLowerCase())), never: names.filter((n) => never.includes(n.toLowerCase())) };
}

/** What a save does to a hero as they are in `hero`: { next, lines, took, shocks }. Nothing is saved. */
function heroBlow(c, call, hero, names) {
  const lines = [];
  const say = (type, payload) => lines.push([type, payload, { characterId: c.characterId }]);
  const out = { next: hero, lines, took: { amount: 0, downed: false }, shocks: 0, killed: null };
  const parts = leftOn(call, c.id, hero);
  if (hurts(parts)) {
    const struck = strikeHero(hero, rules, -parts.reduce((n, p) => n + p.amount, 0), null, parts);
    const { landed, downed, ended, killed, toll, shocks: shook } = outcome(struck.res, 0);
    Object.assign(out, { next: struck.hero, took: { amount: landed, downed }, shocks: shook, killed });
    say('damage_taken', { target: c.name, amount: landed, via: 'dm' });
    for (const ev of [...(ended ? [ended] : []), ...toll]) say(ev.type, ev.payload);
    if (downed) say('downed', { name: c.name, target: c.name });
  }
  for (const name of names) {
    const { hero: next, moved, ended } = conditioned(out.next, name, true);
    out.next = next;
    if (moved) say('condition_gained', { condition: name });
    for (const ev of moved ? ended : []) say(ev.type, ev.payload);
  }
  return out;
}

/** What is new between two copies of a record, as /api/land takes it. */
const newIn = (from, to, keys = changedKeys(from, to)) => {
  const only = (rec) => Object.fromEntries(keys.filter((k) => k in rec).map((k) => [k, rec[k]]));
  return { record: only(to), changed: keys, was: only(from) };
};

/**
 * applyCall() with a server. At a table this is the one write of the fight
 * that is out (`sending`), so whatever is pressed or heard meanwhile goes after
 * it, on top of it. Until the server says yes, what is on this screen can be
 * put back: `undo`.
 */
async function landTogether(call, ids, statOf) {
  const table = isShared();
  if (table) {
    while (sending) await sending; // eslint-disable-line no-await-in-loop
    // The answers of a moment ago go first: a page loaded again now has them.
    if (!base || unread || unsent()) {
      const out = await publish({ quiet: true });
      if (!out.ok) throw new Error(out.moved ? ELSEWHERE : `Nothing was applied. ${out.error || ''}`);
    }
    if (state.call?.id !== call.id) throw new Error(ELSEWHERE);
  }
  const work = landNow(call, ids, statOf, table).finally(() => coming.clear());
  landed = work.then(() => {}, () => {});
  if (!table) return work;
  // Whoever waits for the fight to be sent hears how it went, and no error.
  sending = work.then(() => ({ ok: true }), (err) => ({ ok: false, moved: Boolean(err.moved), lost: false, error: String(err.message) }));
  try { return await work; } finally {
    sending = null;
    if (unread) recover();
    else if (unsent()) publish({ quiet: true });
  }
}

async function landNow(call, ids, statOf, table) {
  const undo = structuredClone(snapshot());
  // As it is at this moment: somebody may have been hit since the press.
  const took = rules3.settleCall(state.call?.id === call.id ? state.call : call, state.combatants, { statOf, rng: cryptoRng('save'), lain }).filter((d) => ids.includes(d.id));
  const did = rules3.landCall(state, took, { linked: isLinked, by: creditedHero() });
  // In the rows that are there: the screen holds them.
  for (const now of did.fight.combatants) Object.assign(find(now.id), now);
  state.call = did.fight.call;
  state.asked = did.fight.asked;
  state.casts = did.fight.casts || {};
  const foes = took.filter((d) => !isLinked(find(d.id))).map((d) => ({ ...d, downed: d.falls }));
  let todo = took.filter((d) => isLinked(find(d.id))).map((d) => {
    const c = find(d.id);
    return { d, c, hero: (getState().characters || []).find((x) => x.id === c.characterId) };
  });
  if (call.puts) {
    const puts = putsOf(call);
    const { names, ends, again } = puts;
    const over = (c) => ends && { ...ends, whose: ends.whose === 'self' ? c.id : ends.whose };
    for (const d of foes) if (!d.pass) d.puts = await putOn(find(d.id), puts, statOf); // eslint-disable-line no-await-in-loop
    for (const t of todo) {
      if (t.d.pass) continue;
      t.d.puts = barred(t.c, names, statOf);
      if (ends || again) for (const name of t.d.puts.got) { coming.add(`${t.c.id}|${name}`); timed(t.c.id, name, true, over(t.c), again); }
    }
    if (call.from?.event) state.casts = rules3.putBy(state.casts, call.from.event, names, [...foes, ...todo.map((t) => t.d)]);
  }
  const again = acts.has(call.id);
  const act = acts.get(call.id) || newAct();
  const spell = call.lays && spellFor(call, [...foes, ...todo.map((t) => t.d)], statOf, table, act, again);
  const mine = fightKey(snapshot());
  const back = () => {
    const more = fightKey(snapshot()) !== mine;
    adopt(undo);
    followHeroes(getState().characters, rules, blocks);
    if (more) toast('What you pressed meanwhile was not kept either: do it again if you still want it.', 'warn');
  };
  acts.set(call.id, act);
  const missed = [];
  let still = true;
  for (let tries = 1; ; tries += 1) {
    for (const t of todo) t.blow = heroBlow(t.c, call, t.hero, t.d.puts?.got || []);
    const hit = todo.filter((t) => changedKeys(t.hero, t.blow.next).length);
    const lines = linesOf([...did.events.map((ev) => [ev.type, ev.payload, { characterId: ev.characterId }]), ...todo.flatMap((t) => t.blow.lines)]);
    if (table) state.odds = oddsNow();
    const sent = structuredClone(snapshot());
    const edit = (base?.edit || 0) + 1;
    const now = { ...sent, edit, by: CLIENT_ID };
    // A field only a newer page knows is left as it is, and what lies on the rows is the server's.
    const fight = table && newIn(base, now, changedKeys(base, now).filter((k) => k === 'edit' || k === 'by' || (FIELDS.includes(k) && k !== 'effects')));
    let reply;
    try {
      // eslint-disable-next-line no-await-in-loop
      reply = await db.land({ act, heroes: hit.map((t) => ({ id: t.hero.id, ...newIn(t.hero, t.blow.next) })), lines, ...(table ? { fight } : {}), ...(spell?.lay?.to.length ? { lay: spell.lay } : {}) });
    } catch (err) {
      const { moves, lost } = err;
      if (moves && tries < 10) {
        const other = moves.fight;
        // Our own last write whose answer was lost, or another window's odds: this goes on top of it.
        const same = other && ((other.by === CLIENT_ID && other.edit === edit) || onlyOdds(base, other));
        if ('fight' in moves && !same) {
          acts.delete(call.id);
          settleAndTell(other);
          throw Object.assign(new Error(ELSEWHERE), { moved: true });
        }
        if (same) base = other;
        for (const t of todo) t.hero = moves.heroes?.[t.hero.id] || t.hero;
        continue;
      }
      if (lost && tries < 10) {
        const gone = todo.filter((t) => lost.includes(t.hero.id));
        todo = todo.filter((t) => !gone.includes(t));
        if (spell?.lay) {
          spell.lay.to = spell.lay.to.filter((x) => !gone.some((t) => t.d.id === x.row || t.hero.id === x.hero));
          // Nobody is left to get it: the act of the cast is not used up.
          if (table && !spell.lay.to.length && state.call?.lays) state.call.lays = { ...state.call.lays, gave: Boolean(call.lays.gave) };
        }
        for (const { c, d } of gone) {
          missed.push({ ...d, why: 'the saved file is damaged or gone' });
          if (d.puts) rules3.dropTimers(state, (t) => t.on === c.id && d.puts.got.includes(t.name));
        }
        still = askAgain(call, gone.map((t) => t.d.id));
        continue;
      }
      back();
      if (err.status) { if (err.status < 500) acts.delete(call.id); throw err; }
      const words = `No answer, so it is not known yet whether this was applied. ${table ? 'The fight is being read again.' : 'Press Apply again.'} Nobody is hurt twice.`;
      // Read again before anything is sent. No trouble is set: its "up to date again" would take these words off the screen.
      if (table) unread = true;
      throw new Error(words);
    }
    acts.delete(call.id);
    const theirs = todo.filter((t) => reply.heroes.some((h) => h.id === t.hero.id) || !hit.includes(t));
    paid.set(call.id, [...(paid.get(call.id) || []), ...theirs.map((t) => t.d.id)]);
    // Written by an earlier press whose answer never came: what it did is what is so.
    const before = again && reply.again;
    if (table) {
      if (!before && reply.fight?.edit === edit && reply.fight.by === CLIENT_ID) {
        base = reply.fight;
        state.effects = base.effects || null;
        settled = sent;
      } else settleAndTell(reply.fight || null);
      clearTimeout(retryTimer);
      setTrouble(null);
    }
    const { characters, characterId } = getState();
    const fresh = (x) => reply.heroes.find((h) => h.id === x.id) || x;
    setState({ characters: (characters || []).map(fresh), ...(reply.heroes.some((h) => h.id === characterId) ? { character: fresh({ id: characterId }) } : {}) });
    followHeroes(getState().characters, rules, blocks);
    if (before) {
      const late = todo.filter((t) => !theirs.includes(t));
      todo = theirs;
      if (!table) askAgain(call, late.map((t) => t.d.id));
    } else tellLines(lines);
    for (const { c, blow: b } of todo) {
      if (b.killed) toast(b.killed, 'bad');
      shockFrom(c, b.shocks);
      if (b.took.downed) fellHere(c);
    }
    if (missed.length) notLanded(call, missed, still);
    return { done: [...foes, ...todo.map((t) => ({ ...t.d, ...t.blow.took }))], spell: spell && { ...spell, said: reply.lay || null } };
  }
}

function notLanded(call, missed, back) {
  toast(`${missed.map((d) => d.name).join(' and ')}: the sheet could not be saved (${missed[0].why}), so nothing landed on them. ${back
    ? 'They are still in the save. Press Apply again.'
    : `Another save is open by now, so put it on by hand with Hit: ${missed.map((d) => `${d.name} ${leftWords(call, d.id)}`).join('; ')}.`}`, 'bad');
}

/** Which conditions this one never has, by their stat block or their sheet and by what lies on them. Lower case. */
export function cannotHave(c, stat) {
  const hero = isLinked(c) && (getState().characters || []).find((x) => x.id === c.characterId);
  const never = hero ? derive(hero, rules || {}).conditionImmunities || []
    : [...rules3.neverHas(stat), ...rulesNow(lain(c)).filter((r) => r.type === 'condition_immunity').flatMap((r) => r.conditions || [])];
  return never.map((x) => String(x).toLowerCase());
}

/** What a failed save puts on somebody. Made again it is the same save, with the DC it had; the next one may have one of its own. */
const putsOf = ({ puts, id, label, ability, dc }) => ({ ...puts, again: puts.again && { ...puts.again, id, label, ability, dc } });

/** The conditions of a failed save, on one of them: { got, never }, by name. */
async function putOn(c, { names, ends, again }, statOf) {
  const out = { got: [], never: [] };
  // A foe who fell by it needs none.
  if (!c || (c.kind !== 'pc' && Number(c.hp) <= 0)) return out;
  const never = cannotHave(c, statOf(c));
  for (const name of names) {
    if (never.includes(name.toLowerCase())) { out.never.push(name); continue; }
    try {
      // eslint-disable-next-line no-await-in-loop
      await addEffect(c.id, name, ends && { ...ends, whose: ends.whose === 'self' ? c.id : ends.whose }, again);
      out.got.push(name);
    } catch (err) { toast(`${name} could not be put on ${c.name}: ${err.message || err}`, 'bad'); }
  }
  return out;
}

/** Hold Person is for a Humanoid. True when a foe's stat block says that it is something else. */
export const notForIt = (lays, c, stat) => Boolean(lays?.only && c.kind !== 'pc' && stat?.type) && !new RegExp(`\\b${lays.only}`, 'i').test(stat.type);

/** Who of these gets the spell this save was asked for. `d.puts` says what they never have. */
const whoGets = (call, done, statOf) => done.filter((d) => {
  const { lays } = call;
  const c = find(d.id);
  if (d.pass || !c || (c.kind !== 'pc' && Number(c.hp) <= 0) || notForIt(lays, c, statOf(c))) return false;
  const never = cannotHave(c, statOf(c));
  d.puts = { got: [], never: lays.conds.filter((x) => never.includes(x.toLowerCase())) };
  return !lays.conds.length || d.puts.never.length < lays.conds.length;
});
/** The caster gave it from their sheet while the save was being asked: then it is there, and once is enough. */
const hasIt = (call, d) => Boolean(call.lays.act) && effectsOn(find(d.id)).some((e) => String(e.id).startsWith(`${call.lays.act}-`));
/** Its caster, as the door for effects knows them: a hero, or the row of a foe. */
const casterOf = ({ by }) => { const row = find(by); return row && !isLinked(row) ? row.id : row?.characterId || by; };
const notPut = (call, got, why) => toast(`${call.lays.name} was not put on ${got.map((d) => d.name).join(' and ')}: ${why}`, 'bad');

/**
 * The spell a save was asked for goes in the same request as the blow, as an
 * effect from its caster, held by their Concentration, and then their sheet does
 * not ask any more: { got, lay }. `lay` is null when they have it already. With no
 * table open only the heroes are the server's; the foes' rows are on this screen.
 */
function spellFor(call, done, statOf, table, blow, again) {
  const { lays } = call;
  const got = whoGets(call, done, statOf);
  // Pressed again after an answer that was lost, it is there by the first press: the server says so, and the foes of this screen still lack it.
  if (!got.length || (!again && got.some((d) => hasIt(call, d)))) return { got, lay: null };
  const to = table ? got.map((d) => ({ row: d.id })) : got.filter((d) => isLinked(find(d.id))).map((d) => ({ hero: find(d.id).characterId }));
  // Who answers later gets it by an act of its own. That is saved with the fight.
  if (table && state.call?.lays) state.call.lays = { ...state.call.lays, gave: true };
  return { got, lay: { act: (!lays.gave && lays.act) || `${blow}-s`, key: lays.key, by: casterOf(lays), to,
    ...(lays.level ? { level: lays.level } : {}), ...(lays.held ? { held: lays.name } : {}), ...(table ? {} : { fight: bare(snapshot()) }) } };
}

/** What became of it. `d.laid` is its name for each who has it. What cannot be is said, and then the cast stays open on the caster's sheet. */
async function spellLanded(call, done, { got, lay, said }, statOf) {
  const table = isShared();
  const mine = done.filter((d) => got.some((x) => x.id === d.id));
  const gave = (on) => { if (state.call?.id === call.id && state.call.lays) state.call.lays = { ...state.call.lays, gave: on }; };
  if (!lay) { for (const d of mine) if (hasIt(call, d)) d.laid = call.lays.name; return; }
  if (said?.error) {
    // The caster's phone was faster than this press: who has it has it, and it is not theirs to hear that it failed.
    await readHeroes().catch(() => {});
    if (!mine.some((d) => hasIt(call, d))) notPut(call, mine, said.error);
    for (const d of mine) if (hasIt(call, d)) d.laid = call.lays.name;
    if (table) { gave(Boolean(call.lays.gave)); await publish({ quiet: true }); }
    return;
  }
  if (said) {
    for (const d of mine) if (table || isLinked(find(d.id))) d.laid = call.lays.name;
    await readHeroes().catch(() => {});
    if (table) await hearFight();
  }
  if (!table) {
    await layFailed(call, mine.filter((d) => !isLinked(find(d.id))), statOf);
    if (said) gave(true);
  }
}

/** The same for a fight that is on this screen alone, once the blow has landed. */
async function layFailed(call, done, statOf) {
  const { lays } = call;
  const got = whoGets(call, done, statOf);
  if (got.some((d) => hasIt(call, d))) { for (const d of got) if (hasIt(call, d)) d.laid = lays.name; return; }
  if (!got.length) return;
  try {
    const row = find(lays.by);
    const by = casterOf(lays);
    const holder = row && !isLinked(row) ? row.concentrating : (await db.get('characters', by).catch(() => null))?.concentration;
    if (lays.held && holder !== lays.name) { notPut(call, got, `${row?.name || 'the caster'} is not concentrating on it`); return; }
    await hand({ act: lays.gave ? newAct() : lays.act || newAct(), do: 'give', key: lays.key, by,
      ...(lays.level ? { level: lays.level } : {}), to: got.map((d) => ({ row: d.id })) }, ownRows());
    for (const d of got) d.laid = lays.name;
    if (state.call?.id === call.id && state.call.lays) state.call.lays = { ...state.call.lays, gave: true };
  } catch (err) { notPut(call, got, String(err.message || err)); }
}

async function landOneByOne(call, settled, atTable, statOf) {
  const heroes = settled.filter((d) => isLinked(find(d.id)));
  const did = rules3.landCall(state, settled, { linked: isLinked, by: creditedHero() });
  // In the rows that are there: the screen holds them.
  for (const now of did.fight.combatants) Object.assign(find(now.id), now);
  state.call = did.fight.call;
  state.asked = did.fight.asked;
  state.casts = did.fight.casts || {};
  await publish({ quiet: true });
  applying.set(call.id, null);
  atTable();
  const done = settled.filter((d) => !heroes.includes(d)).map((d) => ({ ...d, downed: d.falls }));
  const missed = [];
  // The sheets first and the Story after them: the save is off the desk by
  // now, so a hero who still waits when this page goes away is never hurt.
  const tells = [];
  for (const d of heroes) {
    const c = find(d.id) || { id: d.id, name: d.name };
    try {
      // eslint-disable-next-line no-await-in-loop
      const { tell, ...took } = await landOnHero(c, call);
      done.push({ ...d, ...took });
      if (tell) tells.push(tell);
    } catch (err) { missed.push({ ...d, why: String(err.why || err.message || err) }); }
  }
  if (missed.length) {
    notLanded(call, missed, askAgain(call, missed.map((d) => d.id)));
  }
  for (const ev of did.events) {
    // eslint-disable-next-line no-await-in-loop
    await logAfter(ev.type, ev.payload, { characterId: ev.characterId });
  }
  for (const tell of tells) await tell(); // eslint-disable-line no-await-in-loop
  if (call.puts) {
    const puts = putsOf(call);
    for (const d of done) if (!d.pass) d.puts = await putOn(find(d.id), puts, statOf); // eslint-disable-line no-await-in-loop
  }
  if (call.puts && call.from?.event) { state.casts = rules3.putBy(state.casts, call.from.event, call.puts.names, done); publish({ quiet: true }); }
  return done;
}

const hurts = (parts) => parts.some((p) => p.amount > 0);
/** What the save leaves this hero of each kind, before their defences. Evasion is on the sheet. */
const leftOn = (call, id, hero) => rules3.savedParts(call, id, { evades: rules3.heroEvades(call, derive(hero, rules || {})) });

/** The same as the DM reads it: "9 bludgeoning and 7 cold". */
function leftWords(call, id) {
  const hero = (getState().characters || []).find((x) => x.id === find(id)?.characterId);
  return (hero ? leftOn(call, id, hero) : rules3.savedParts(call, id)).filter((p) => p.amount > 0)
    .map((p) => `${p.amount}${p.type ? ` ${p.type}` : ''}`).join(' and ') || 'nothing';
}

/** What is left of a save, on a hero's own sheet. `tell` writes it in the Story. */
async function landOnHero(c, call) {
  if (!hurts(rules3.savedParts(call, c.id))) return { amount: 0, downed: false };
  let res = null;
  await changeHero(c, (hero) => {
    // Runs again when another device was first: by the hero as they are then.
    res = null;
    const parts = leftOn(call, c.id, hero);
    if (!hurts(parts)) return hero;
    const out = strikeHero(hero, rules, -parts.reduce((n, p) => n + p.amount, 0), null, parts);
    res = out.res;
    return out.hero;
  });
  if (!res) return { amount: 0, downed: false };
  const { landed, downed, ended, killed, toll, shocks: shook } = outcome(res, 0);
  if (killed) toast(killed, 'bad');
  shockFrom(c, shook);
  if (downed) fellHere(c);
  const who = { characterId: c.characterId || null };
  return { amount: landed, downed, tell: async () => {
    await logAfter('damage_taken', { target: c.name, amount: landed, via: 'dm' }, who);
    if (ended) await tellEnds(c, [ended]);
    if (toll.length) await tellEnds(c, toll);
    if (downed) await logAfter('downed', { name: c.name, target: c.name }, who);
  } };
}

/** Put these back into the save with the answers they gave. False when another save is open by now. */
function askAgain(call, ids) {
  if (!state.call) state.call = { ...call, targets: [], answers: {} };
  else if (state.call.id !== call.id) return false;
  for (const id of ids) {
    if (!find(id) || state.call.targets.includes(id)) continue;
    state.call.targets = [...state.call.targets, id];
    state.call.answers = { ...state.call.answers, [id]: call.answers[id] };
  }
  if (!state.call.targets.length) state.call = null;
  publish({ quiet: true });
  return true;
}

/* ---------- a cast that asks for a save ---------- */

// The last casts of the Story, as this screen read them. What still waits is
// worked out from them each time: a save that is dropped waits again.
let castLines = null;
const seenRituals = new Set();
const openedAt = Date.now();

// When this page heard of each cast that asks for a save and belongs to no fight, by its own clock.
// 0 is one that was there already, and nobody here can say since when: a fight
// takes only those of the last minutes with it.
const heardAt = new Map();
let listening = false;
/** True when it is one of those, and new to this page. */
const hearCast = (ev, at) => {
  if (ev.type !== 'spell_cast' || !ev.payload?.ask || ev.fightId || !ev.id || heardAt.has(ev.id)) return false;
  heardAt.set(ev.id, at);
  return true;
};
// The fight this page began: { fight, saved }, `saved` being when the table had it. What the
// server heard before that, this page may hear a moment after: hearsLate() in core/fight.js.
let begun = null;
// What this page wrote itself is not told to it by the server.
subscribe((ev) => hearCast(ev, Date.now()));
/** The DM has seen to these: no later fight takes them along. */
function seenTo(ids) { for (const id of ids) heardAt.set(id, 0); }
/** The same, of the fight another window has, while this one is on another of the DM's screens. */
export async function hearSeenTo() {
  if (isShared() && session.isDm()) seenTo((await pull().catch(() => null))?.asked || []);
}
/** [[id, when]], oldest first. */
export const heardCasts = () => [...heardAt];

/** The casts that wait for the DM: [{ id, characterId, spell, ask, early }]. */
export const castsWaiting = () => rules3.openAsks(castLines || [], state);

/** Those seen to that stand open on their caster's sheet: [{ id, characterId, spell, ended }]. */
export const castsOwed = () => rules3.owedCasts(castLines || [], state, getState().characters).filter((x) => !landing.has(x.id));

/** The DM has read what became of that one. */
export function putCastAway(id) { state.casts = { ...state.casts, [id]: { ...state.casts[id], away: true } }; }

/** What the players rolled that nobody has taken yet: openHits() in core/fight.js. */
export function hitsWaiting() {
  const told = rules3.toldHits(castLines);
  return rules3.openHits(castLines || [], state).flatMap((hit) => {
    const t = toldNow.get(hit.id) || told.get(hit.id);
    // A miss that was told needs no answer: its line stands until the turn goes on, for a DM who sees it otherwise.
    if (t && !t.hit && hit.waits && t.turn !== turnKey()) return [];
    return [t ? { ...hit, told: { hit: t.hit, on: t.on } } : hit];
  });
}
// hit id -> what the phone of its player was told from this page, and in which turn.
const toldNow = new Map();
const TELL_MS = 2 * 60 * 1000;       // an older roll was settled by voice
/** Their phone says "Hit" or "Missed". It gets that word and the name they see anyway, and never the Armor Class. */
export function tellHit(hit, c, lands) {
  const was = toldNow.get(hit.id);
  toldNow.set(hit.id, { hit: lands, on: c?.id || null, turn: turnKey() });
  const seen = c && c.side === 'enemy' && !c.hidden;
  log('hit_told', { of: hit.id, weapon: hit.what, hit: lands, ...(seen ? { on: c.id, name: c.name } : {}) }, { characterId: hit.characterId })
    .catch(() => { if (was) toldNow.set(hit.id, was); else toldNow.delete(hit.id); });
}
/** A roll for the foe its player tapped is answered at once, where the table has it so. */
function tellHits() {
  const rule = settingsOf(sourcesNow().tableRules, 'hit-first');
  if (!isShared() || !session.isDm() || !state.started || (rule && (!rule.on || rule.says === 'dm'))) return;
  for (const hit of hitsWaiting()) {
    if (!hit.waits || hit.told || !hit.aim || !hit.characterId || !(Date.now() - Date.parse(hit.at) < TELL_MS)) continue;
    const c = find(hit.aim);
    const ac = c && nowOf(c).ac;
    if (c && (hit.crit || ac > 0)) tellHit(hit, c, hit.crit || hit.total >= ac + (stage.cover?.(hit.id, c.id) || 0));
  }
}

/** These are seen to: they landed on that row, or they missed. Extra dice that go with one of them read it from here. */
export function answerHits(ids, on = '') {
  state.struck = [...state.struck.filter((x) => !ids.includes(x)), ...ids].slice(-rules3.ASKED_KEPT);
  state.blows = Object.fromEntries([...Object.entries(state.blows).filter(([id]) => !ids.includes(id)), ...ids.map((id) => [id, on])].slice(-rules3.ASKED_KEPT));
}
/** A hit and the dice that go with it: their ids, and what they do together. */
export const hitIds = (hit) => [hit.id, ...(hit.riders || []).map((r) => r.id)];
export const hitParts = (hit) => [...hit.parts, ...(hit.riders || []).flatMap((r) => r.parts)];

/** The DM said the Armor Class of one that had none written down. */
export function setAc(id, ac) {
  const c = find(id);
  if (c && Number.isInteger(ac) && ac >= 1 && ac <= 99) c.ac = ac;
}

/** Put one on somebody. Resolves to what blow() says, or null when it was seen to already. */
export async function landHit(hit, id) {
  if (!find(id) || state.struck.includes(hit.id)) return null;
  const ids = hitIds(hit);
  const parts = hitParts(hit);
  answerHits(ids, id);           // now: a second press is no second blow
  const total = parts.reduce((n, p) => n + p.amount, 0);
  if (!total) return { landed: 0 };
  try {
    return await blow(id, -total, null, { quiet: true, parts, from: hit.characterId, crit: hit.crit === true });
  } catch (err) {
    state.struck = state.struck.filter((x) => !ids.includes(x));
    state.blows = Object.fromEntries(Object.entries(state.blows).filter(([x]) => !ids.includes(x)));
    throw err;
  }
}

/** "Nothing to ask": this one is seen to. */
export function answerCast(id) {
  state.asked = [...state.asked.filter((x) => x !== id), id].slice(-rules3.ASKED_KEPT);
}

// The book's longest is 70 minutes. A day and ten leaves room for homebrew.
const RITUAL_MOST = 1450;
const isMinutes = (n) => Number.isInteger(n) && n >= 1 && n <= RITUAL_MOST;

/** Rituals cast since this page was opened, until pressed away: [{ id, characterId, spell, minutes }]. */
export const ritualsHeard = () => (castLines || []).filter((ev) => ev.payload?.ritual === true && typeof ev.id === 'string'
  && !seenRituals.has(ev.id) && isMinutes(ev.payload.minutes))
  .map((ev) => ({ id: ev.id, characterId: ev.characterId || null,
    spell: String(ev.payload.spell || 'a spell').slice(0, 60), minutes: ev.payload.minutes }));

export function ritualSeen(id) { seenRituals.add(id); }

/** Take the casts in, and the lines of those that were taken back. True when what waits, or a Ritual to tell of, is not what it was. */
export function takeCasts(events) {
  const key = () => JSON.stringify([castsWaiting().map((x) => x.id), hitsWaiting().map((x) => [hitIds(x), x.waits, x.told?.hit]), ritualsHeard().map((x) => x.id), momentsWaiting().map((x) => x.id)]);
  const was = key();
  // A Ritual from before this page was opened is in the Story. The clocks are
  // asked once, for the first read: what comes after that is new.
  if (!castLines) for (const ev of events || []) if (!(Date.parse(ev.ts) >= openedAt)) seenRituals.add(ev.id);
  castLines = events || [];
  momentsIn(castLines);
  const moved = Boolean(stage.heard?.(castLines));
  tellHits();
  return moved || key() !== was;
}

/**
 * Reads of the same thing overlap: each wake begins its own, and none waits for
 * the last. Called when one begins, it gives what says, at the end,
 * whether to take the answer in: not when a later one was taken in already.
 */
function turns() {
  let begun = 0;
  let taken = 0;
  return () => {
    begun += 1;
    const mine = begun;
    return () => { if (mine < taken) return false; taken = mine; return true; };
  };
}
const castTurn = turns();
const wordTurn = turns();

/** Read them, for the DM or with no table, fight or no fight. */
export async function hearCasts() {
  if (isShared() && !session.isDm()) return false;
  const newest = castTurn();
  const [cast, swung] = await Promise.all([query({ type: 'spell_cast', limit: rules3.ASKED_KEPT }).catch(() => null),
    state.started ? query({ type: ['attack', 'attack_damage', 'hit_told', 'stepped', ...(fumbleRule()?.on ? ['fumble'] : [])], limit: 120 }).catch(() => null) : []]);
  if (!cast || !swung) return false;
  const casts = [...cast, ...swung];
  const fresh = cast.filter((ev) => hearCast(ev, listening ? Date.now() : 0));
  if (listening && fresh.length && begun?.fight === state.fightId && state.started && rules3.hearsLate(begun.saved, Date.now())) {
    state.early = rules3.withLate(state.early, fresh.map((ev) => ev.id));
    if (isShared()) publish({ quiet: true });
  }
  listening = true;
  // Was one of those that wait taken back? The journal is read from the oldest
  // of them on, and whole: a limit would lose the line, or crowd out the casts.
  // With no fight yet, of those that would wait if it began now.
  const about = state.started ? { ...state, call: null } : { started: true, fightId: 'next', early: rules3.earlyOf(heardAt, Date.now()) };
  const waits = new Set([...rules3.openAsks(casts, about).map((x) => x.id),
    ...rules3.openHits(cast, state).map((x) => x.id.split(':')[0])]);
  const [since] = casts.filter((ev) => waits.has(ev.id)).map((ev) => ev.ts).sort();
  const back = since ? await query({ type: 'journal', since }).catch(() => null) : [];
  return Boolean(back) && newest() && takeCasts([...casts, ...back]);
}

/* ---------- what the players say into the fight ---------- */

// "I react", as it was called across the table, until the DM has seen to it.
let reactions = [];
const answered = new Set();
const CALL_KEEPS_MS = 3 * 60 * 1000;

/** Who is calling for a reaction right now: [{ key, who, what }]. */
export const reactionCalls = () => reactions;

/** The DM has heard that one. */
export function answerReaction(key) {
  answered.add(key);
  state.heard = [...state.heard, key].slice(-30);
  reactions = reactions.filter((r) => r.key !== key);
}

/**
 * Take what the phones said: a total for the save being asked, and calls for
 * a reaction in this fight. True when something on the screen changed.
 */
export function takeWords(events, now = Date.now()) {
  let changed = false;
  const calls = [];
  for (const ev of events || []) {
    const said = ev.payload || {};
    const row = ev.characterId && state.combatants.find((c) => c.kind === 'pc' && c.characterId === ev.characterId);
    if (!row) continue;
    if (ev.type === 'save_rolled' && state.call && said.call === state.call.id) {
      if (rules3.answerCall(state.call, row.id, { total: said.total, nat: said.nat ?? null,
        by: said.by === 'hand' ? 'hand' : 'player' })) changed = true;
    }
    const key = `${ev.characterId}|${ev.ts}`;
    if (ev.type === 'reaction_called' && state.started && ev.fightId === state.fightId
      && !answered.has(key) && !state.heard.includes(key) && now - Date.parse(ev.ts) < CALL_KEEPS_MS) {
      calls.push({ key, id: row.id, who: row.name, what: String(said.what || '').slice(0, 60) });
    }
  }
  if (calls.map((c) => c.key).join() !== reactions.map((c) => c.key).join()) changed = true;
  if (calls.some((c) => !reactions.some((r) => r.key === c.key))) sfx.play('reaction');
  reactions = calls;
  return changed;
}

/** Read them, while there is a fight to say them into. */
export async function hearWords() {
  if (!isShared() || !session.isDm() || !state.started) return false;
  const newest = wordTurn();
  const events = await query({ type: ['save_rolled', 'reaction_called'], limit: 60 }).catch(() => null);
  return Boolean(events) && newest() && takeWords(events);
}

/** Everything the DM's fight hears from the phones. True when a row changed. */
export async function hearTable() {
  const all = await Promise.all([hearRolls(), hearWords(), hearCasts(), hearPhones()]);
  return all.some(Boolean);
}

/** The Story is about the heroes: what a foe lost is only on the screen. */
async function tellEnds(c, events) {
  if (c.kind !== 'pc') return;
  for (const ev of events) await logAfter(ev.type, ev.payload, { characterId: c.characterId || null });
}

/** Change what one of them concentrates on: the hero's record, or the row of who has none. */
async function changeHeld(id, work) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return null;
  let out;
  if (isLinked(c)) await changeHero(c, (hero) => { out = work(hero); return out.hero; });
  else { out = work(asHolder(c)); Object.assign(c, fromHolder(out.hero)); }
  await tellEnds(c, out.events);
  return out;
}

// The saves and their buttons. Fetched for the first who needs them, so that no
// first screen waits for it.
let focus = null;

/** What is owed or was lost, in a line of the fight. */
function heldNote(c, characters, redraw, notSaved) {
  if (!c.concentrating && !c.concentrationLast) return null;
  if (!focus) { import('../combat/focus.js').then((m) => { focus = m; redraw(); }, () => {}); return null; }
  const hero = isLinked(c) && heroOf(c, characters);
  return focus.rowNote(c, hero && derive(hero, rules),
    { laid: { effects: state.effects?.[c.id], conditions: c.conditions }, hidesOnly: Boolean(hero), change: (work) => changeHeld(c.id, work) }, redraw, notSaved);
}

/* ---------- effects ---------- */

let fx = null;      // ui/components/effects.js, for the first who needs it
let keptFor = null; // the fight that the DM's own conditions were read for
let redrawFight = () => {};
const needEffects = () => import('../../ui/components/effects.js').then(async (m) => { await m.ready(); fx = m; return m; });

/** The fight for the door, when it is only on this screen. */
const ownRows = () => (isShared() ? null : { fight: snapshot(), keep(effects, rows = {}) {
  state.effects = effects;
  for (const c of state.combatants) Object.assign(c, rows[c.id]);
} });
const anyEffects = () => Object.keys(state.effects || {}).length > 0
  || (getState().characters || []).some((c) => c.effects?.length || c.concentrationId);

/** With no table open this screen is the clock of its own fight. */
let clocked = false;   // the server was told of it, so its end is told too
function runClock() {
  if (!anyEffects() && !clocked) return;
  clocked = state.started;
  import('../../core/hand.js').then(async (m) => {
    const before = JSON.stringify(state.effects);
    if (await m.tick('stage', ownRows().fight, ownRows().keep) || JSON.stringify(state.effects) !== before) redrawFight();
  }).catch((err) => toast(String(err.message || err), 'bad'));
}

/** Lay something on somebody: the list or the DM's own. */
async function giveEffect(to = []) {
  try {
    const m = await needEffects();
    // The door looks at the fight as it was sent, so what is new here goes first.
    if (isShared()) await publish();
    const given = await m.dmGive({ to, live: isShared() ? snapshot() : null, rows: ownRows(), async prepare(by, spell) {
      const c = state.combatants.find((x) => x.id === by);
      if (!c || isLinked(c) || c.concentrating === spell) return;
      setConcentration(by, spell);
      await publish();
    } });
    if (given && isShared()) await hearFight();
  } catch (err) { toast(String(err.message || err), 'bad'); }
  redrawFight();
}

/** Give one of the DM's own effects at once: { act, own, time }. Throws what the server said. */
export async function layOwn(to, ask) {
  if (isShared()) await publish();
  await hand({ ...ask, do: 'give', to: [to] }, ownRows());
  if (isShared()) await hearFight();
  redrawFight();
}

/** Take an effect off a hero by its id, or off { hero } or { row }. Throws what the server said. */
export async function endOwn(who, effect) {
  await hand({ do: 'end', on: typeof who === 'string' ? { hero: who } : who, effect }, ownRows());
  if (isShared()) await hearFight();
  redrawFight();
}

/** What the DM laid on one in the fight, by its name: the effect, or null. */
export function ownOn(c, name) {
  const all = isLinked(c) ? (getState().characters || []).find((h) => h.id === c.characterId)?.effects : lain(c);
  return (all || []).find((e) => e?.key === `own:${name.toLowerCase()}` && !e.over) || null;
}
export const SURPRISED = 'Surprised';
async function noLongerSurprised() {
  const all = state.combatants.map((c) => [c, ownOn(c, SURPRISED)]).filter(([, e]) => e);
  // The door looks at the fight as it was sent, so that it has begun goes first.
  if (all.length && isShared()) await publish();
  for (const [c, e] of all) {
    // eslint-disable-next-line no-await-in-loop
    await endOwn(isLinked(c) ? { hero: c.characterId } : { row: c.id }, e.id).catch((err) => toast(`${c.name} is still marked as surprised: ${err.message}`, 'warn'));
  }
}

/** A short line per combatant, for pasting into notes or the chronicle. */
export function summary() {
  return state.combatants
    .map((c) => `${c.name} ${c.hp}/${c.hpMax}`
      + (c.conditions.length ? ` [${c.conditions.join(', ')}]` : ''))
    .join(' · ');
}

/* ------------------------------------------------------------------ */
/* rendering                                                           */
/* ------------------------------------------------------------------ */

const heroOf = (c, characters) => (c.kind === 'pc'
  && (characters || []).find((x) => x.id === c.characterId)) || null;

/* ---------- whose blow it was ---------- */

// Who the DM said it was, for one turn. The next turn starts from whoever is up.
let namedFor = null;

const turnKey = () => rules3.turnKeyOf(state);

/**
 * The hero a hit on a foe counts for: the one whose turn it is, unless the
 * DM said otherwise. On a foe's turn, and before initiative, nobody.
 */
export function creditedHero() {
  if (!state.started) return null;
  if (namedFor?.turn === turnKey()) return namedFor.hero;
  const up = state.combatants[state.turn];
  return (up?.kind === 'pc' && up.characterId) || null;
}

/** Say whose blows these are, until the turn moves on. Null is nobody. */
export function creditTo(hero) { namedFor = { turn: turnKey(), hero: hero || null }; }

function creditRow(characters, redraw) {
  const heroes = state.combatants.filter((c) => c.kind === 'pc' && c.characterId);
  if (!state.started || !heroes.length || !state.combatants.some((c) => c.side === 'enemy')) return null;
  const now = creditedHero();
  const row = el('div', { class: 'credit', role: 'group', 'aria-label': 'Who hits on a foe count for' },
    el('span', { class: 'credit-ask' }, 'Hits on foes count for'));
  const choice = (id, label, mark = null) => el('button', {
    class: 'credit-one', type: 'button', 'aria-pressed': String(now === id),
    'data-keep': `credit:${id || 'nobody'}`,
    onClick: () => { creditTo(id); redraw(); },
  }, mark, label);
  for (const c of heroes) {
    const look = classOf(heroOf(c, characters));
    row.append(choice(c.characterId, c.name, look && crest(look, { size: 18 })));
  }
  row.append(choice(null, 'No one'));
  return row;
}

/* ---------- how hard it is ---------- */

/**
 * The gauge beside the builder. The same three budgets fightDifficulty()
 * reads, against the heroes in the fight - or the whole party before any of
 * them is in it, because that is who is about to be.
 */
function difficultyGauge(characters, sources) {
  const { xp, unrated } = fightReport();
  let levels = [...state.combatants, ...state.gone]
    .filter((c) => c.kind === 'pc').map((c) => c.level).filter(Boolean);
  const guessed = !levels.length;
  if (guessed) levels = (characters || []).map((ch) => derive(ch, sources).level).filter(Boolean);
  const said = [];
  if (guessed && levels.length) said.push('Weighed against the whole party until somebody is added.');
  if (unrated) said.push(`${unrated} typed in by hand, not counted.`);
  return budgetGauge({ id: 'stage-difficulty', levels, xp, note: said.join(' ') });
}

/** The three budgets as a dial, and where this much XP puts the needle. */
export function budgetGauge({ id, levels, xp, note = '' }) {
  const to = (d) => encounterBudget(levels, d);
  return gauge({
    id, title: 'How hard this is', unit: 'XP', note,
    value: levels.length && xp ? xp : null,
    empty: levels.length ? 'Add some foes to see how hard the fight is.'
      : 'Once there is a party, this shows how hard the fight is.',
    bands: [
      { to: to('low'), label: 'Low', status: 'good' },
      { to: to('moderate'), label: 'Moderate' },
      { to: to('high'), label: 'High', status: 'warn' },
      { label: 'Beyond high', status: 'bad' },
    ],
  });
}

/* ---------- the panel ---------- */

/**
 * One renderer for both sides of the screen.
 *
 * `readOnly` is the player's view: the same initiative order, the same round
 * and turn, no controls. Writing a second renderer for players is how the two
 * views drift until they disagree about whose turn it is.
 *
 * `mine` is the set of character ids this browser owns, so a player can find
 * their own line at a glance.
 */
export function runnerPanel({ characters = [], sources, monsters = [], redraw,
  readOnly = false, mine = null, desk = null }) {
  const panel = el('div', { class: 'panel rivets fight' });
  panel.append(el('span', { class: 'lvl' },
    readOnly ? 'The fight' : 'Encounter'));
  followHeroes(characters, sources);
  redrawFight = redraw;
  if (!fx && anyEffects()) needEffects().then(redraw, () => {});
  // The conditions that the DM wrote stand with the others. Asked for once in each fight.
  if (!readOnly && state.combatants.length && keptFor !== (state.fightId || 'next')) {
    keptFor = state.fightId || 'next';
    activeCampaign().then((c) => (c?.ownEffects?.length ? needEffects().then((m) => m.readKept()).then(redraw) : null)).catch(() => {});
  }
  if (fx && !readOnly) for (const c of state.combatants) if (!isLinked(c)) fx.rowHp(c, state.effects?.[c.id]);
  // Once per render, before any row: which row just became active, and
  // whether the round has turned.
  noteTurn();

  const empty = !state.combatants.length;
  const current = state.combatants[state.turn];
  const rows = () => {
    // On the stage the rows stand in four lanes, and these are the list: fightdesk.js.
    const rowOf = new Map(state.combatants.map((c, i) => [c.id, combatantRow(c, i, redraw, { readOnly, mine, characters, desk, sources, monsters })]));
    const staged = !readOnly && desk?.asLanes?.(rowOf, { characters, sources, monsters, redraw });
    if (staged) return staged;
    const list = el('div', { class: `order${readOnly ? ' is-read' : ''}` });
    list.append(el('div', { class: 'order-head', 'aria-hidden': 'true' },
      el('span', {}, 'Turn'), el('span', {}, 'Name'), el('span', {}, 'Hit points'),
      el('span', {}, 'AC'), readOnly ? null : el('span', {}, 'Damage or healing')));
    list.append(...rowOf.values());
    return list;
  };

  if (readOnly) {
    if (empty) {
      panel.append(el('h3', {}, 'No fight running'));
      panel.append(el('p', { class: 'muted fine' },
        'When the DM starts an encounter it appears here, with the turn '
        + 'order and whose turn it is.'));
      return panel;
    }
    panel.append(el('h3', {}, state.started
      ? `Round ${state.round}${current ? ` - ${current.name}'s turn` : ''}`
      : 'The DM has not rolled initiative yet'));
    if (!state.started) {
      // The server sends the heroes and nobody else before the start: _lined_up in tools/table.py.
      panel.append(el('p', { class: 'muted fine' },
        `The heroes who are lined up stand here. ${!bySides() && state.combatants.some((c) => mine?.has(c.characterId)) ? 'You can roll your own initiative now. ' : ''}When the DM starts the fight, you see everybody who is in it.`));
    } else if (!state.showMonsterHp) {
      panel.append(el('p', { class: 'muted fine' },
        'The DM is keeping enemy hit points hidden. You see how hurt they '
        + 'look, which is what you would see from where you are standing.'));
    }
    if (state.combatants.some((c) => c.ac === undefined)) {
      panel.append(el('p', { class: 'muted fine' },
        'The DM keeps the Armor Class of foes hidden. Say your total, and the DM says if it hits.'));
    }
    panel.append(rows());
    return panel;
  }

  // --- where we are, and the one action that fits this moment -----------
  const head = el('div', { class: 'fight-head' });
  const say = el('div', { class: 'fight-now' });
  if (state.started) {
    say.append(el('h3', {},
      `Round ${state.round}${current ? ` — ${current.name}'s turn` : ''}`));
    const after = rules3.nextUp(state);
    if (after) say.append(el('p', { class: 'muted fine' }, `Then ${after.name}`));
  } else if (empty) {
    say.append(el('h3', {}, 'No fight yet'));
    say.append(el('p', { class: 'muted fine' },
      'Add the party and the foes, then roll initiative. Resistances are worked out for you.'));
  } else {
    say.append(el('h3', {}, `${state.combatants.length} in the fight`));
    say.append(el('p', { class: 'muted fine' }, 'Roll initiative when everyone is in.'));
    if (isShared()) say.append(el('p', { class: 'fine', 'data-unmet': '' }, 'Players do not see the foes yet. They see them when you roll initiative.'), whereRow(redraw));
  }

  const controls = el('div', { class: 'btnrow', 'data-press': `turn|${state.fightId}|${state.round}|${upId()}|${state.combatants.length}` });
  if (!state.started && !empty) {
    controls.append(el('button', {
      class: 'act',
      onClick: () => {
        const begun = startFight();
        if (state.started) redraw(); else begun.then(redraw);
      },
    }, 'Roll initiative & start'));
  } else if (state.started) {
    // The step itself is done before the first redraw. What it ended on a
    // hero is taken off their sheet after it, and shown when that is saved.
    const go = (by) => () => {
      turn(by).then((did) => { if ((did?.ended || did?.back || []).some((t) => t.cond)) redraw(); }, redraw);
      redraw();
    };
    controls.append(el('button', { class: 'act', 'data-keep': 'fight:next', onClick: go(1) }, 'Next turn'));
    controls.append(el('button', { class: 'act ghost', 'data-keep': 'fight:back', onClick: go(-1) }, 'Back'));
  }
  if (isShared() && !empty) {
    const shows = (field, words, title) => el('button', {
      class: 'act ghost small', title,
      onClick: () => {
        state[field] = !state[field];
        publish();
        redraw();
      },
    }, state[field] ? `${words}: shown` : `${words}: hidden`);
    controls.append(shows('showMonsterHp', 'Enemy HP', 'Whether players see enemy hit points as numbers or as a band'),
      shows('showMonsterAc', 'Enemy AC', (settingsOf(getState().tableRules, 'odds')?.show || 'numbers') === 'numbers'
        ? 'Whether players see the Armor Class of enemies. The odds they see are numbers, and by those it can be worked out: Mechanics, "The odds players see"' : 'Whether players see the Armor Class of enemies'));
  }
  if (characters.length || !empty) {
    controls.append(el('button', { class: 'act ghost small', 'data-keep': 'fight:give', onClick: () => giveEffect() }, 'Give an effect'));
  }
  if (!empty) {
    controls.append(el('button', {
      class: 'act ghost small',
      title: 'End the fight and take everyone out of it',
      onClick: () => {
        if (state.started && !window.confirm('End the encounter and clear everyone?')) return;
        // Shared as well as local: leaving a finished fight on the players'
        // screens is worse than not sharing it at all.
        endFight().then(redraw);
        redraw();
      },
    }, 'Clear'));
  }
  head.append(say, controls);
  panel.append(head);
  const foesOut = state.started && !state.combatants.some((c) => c.side === 'enemy' && c.kind !== 'pc' && c.hp > 0);
  const xp = foesOut ? fightXp() : empty ? overXp : null;
  if (xp) panel.append(xpLines(xp, foesOut ? 'The foes are out' : 'The last fight'));

  if (!empty) {
    // What the last step did, what a player is calling, and the save being
    // asked: all of it wants the DM before the list does.
    if (state.notes?.lines?.length && state.started && state.notes.id === current?.id) {
      panel.append(el('ul', { class: 'turn-notes', role: 'status', 'aria-label': 'At the start of this turn' },
        state.notes.lines.map((line) => el('li', {}, line))));
    }
    if (desk) panel.append(...desk.top({ characters, sources, monsters, redraw }));
    const credit = creditRow(characters, redraw);
    // Among the buttons of the turn there is no room for the switch of the stage on a laptop, and here there is.
    const stageAt = desk?.stageSwitch && isShared() ? desk.stageSwitch(redraw) : null;
    if (credit && stageAt) credit.append(stageAt); else if (stageAt) controls.append(stageAt);
    if (credit) panel.append(credit);
    panel.append(rows());
  }
  panel.append(builder({ characters, sources, monsters, redraw, desk }));
  return panel;
}

/** Where the fight is: the picture behind it on the players' screens. */
function whereRow(redraw) {
  const pick = el('select', { 'data-keep': 'fight:where' }, el('option', { value: '' }, 'The land you are in'),
    Object.entries(FIGHT_PLACES).map(([id, name]) => el('option', { value: id, selected: id === state.where || null }, name)));
  pick.addEventListener('change', () => { state.where = pick.value || null; stage.elsewhere?.(); publish(); redraw(); });
  return el('div', { class: 'builder-line fight-where' }, el('label', { title: 'The picture behind the fight, on the players\u2019 screens' }, 'Where it is', pick));
}

/** Who else is in it, and what that does to how hard it is. */
function builder({ characters, sources, monsters, redraw, desk }) {
  const box = el('div', { class: 'builder' });
  const make = el('div', { class: 'builder-make' });
  box.append(make, el('div', { class: 'builder-gauge' }, difficultyGauge(characters, sources)));
  make.append(el('h3', {}, 'Add'));

  const addRow = el('div', { class: 'btnrow' });
  const out = characters.filter((ch) => !state.combatants.some((c) => c.characterId === ch.id));
  for (const ch of out) {
    addRow.append(el('button', {
      class: 'act ghost small',
      onClick: () => { addCharacter(ch, sources); redraw(); },
    }, `+ ${ch.name || 'Unnamed'}`));
  }
  if (out.length > 1) {
    addRow.append(el('button', {
      class: 'act small',
      onClick: () => { for (const ch of out) addCharacter(ch, sources); redraw(); },
    }, 'Everyone'));
  }
  if (characters.length && !out.length) {
    addRow.append(el('span', { class: 'muted fine' }, 'Every hero is already in.'));
  }
  if (addRow.children.length) make.append(addRow);

  // Monster search: type, pick, choose how many.
  const search = el('input', {
    type: 'text', placeholder: 'Add a monster by name...', 'data-keep': 'monster-search',
    'aria-label': 'Monster name',
  });
  const results = el('div', { class: 'btnrow builder-found' });
  const countInput = el('input', {
    type: 'number', min: '1', max: '20', value: '1', 'aria-label': 'How many',
    'data-keep': 'monster-count',
  });
  search.addEventListener('input', () => {
    const q = search.value.trim().toLowerCase();
    results.innerHTML = '';
    if (q.length < 2) return;
    const hits = monsters
      .filter((m) => m.name.toLowerCase().includes(q))
      .slice(0, 8);
    for (const m of hits) {
      results.append(el('button', {
        class: 'act ghost small',
        onClick: () => {
          addMonsters(m, Math.max(1, Math.min(20, Number(countInput.value) || 1)));
          search.value = ''; countInput.value = '1'; results.innerHTML = '';
          redraw();
        },
      }, `${m.name} (CR ${m.cr})`));
    }
    if (!hits.length) results.append(el('span', { class: 'muted fine' }, 'Nothing by that name.'));
  });
  make.append(el('div', { class: 'builder-line' }, el('label', {}, 'How many', countInput), search), results);

  // Custom combatant, for the thing that is not in any book.
  const cName = el('input', { type: 'text', placeholder: 'Name', 'data-keep': 'custom-name' });
  const cAc = el('input', { type: 'number', value: '12', 'data-keep': 'custom-ac' });
  const cHp = el('input', { type: 'number', value: '15', 'data-keep': 'custom-hp' });
  make.append(el('div', { class: 'builder-line is-custom' },
    el('label', { class: 'grow' }, 'Not in a book', cName),
    el('label', {}, 'AC', cAc),
    el('label', {}, 'HP', cHp),
    el('button', {
      class: 'act ghost small',
      onClick: () => {
        if (!cName.value.trim()) return toast('Give it a name', 'warn');
        addCustom({ name: cName.value.trim(), ac: cAc.value, hp: cHp.value });
        cName.value = ''; cAc.value = '12'; cHp.value = '15';
        redraw();
        return null;
      },
    }, 'Add')));
  if (desk) make.append(...desk.build({ characters, sources, monsters, redraw }));
  // Before the fight it stands under the button that begins it.
  if (state.started && isShared()) make.append(whereRow(redraw));
  return box;
}

/* ---------- one line of the order ---------- */

// What a band looks like when the number is withheld.
const BAND_LABEL = { unhurt: 'Unhurt', hurt: 'Hurt', bloodied: 'Bloodied',
  down: 'Down' };

// The six conditions a fight actually uses. A line shows these and any other
// it already has.
const COMMON = ['Prone', 'Grappled', 'Restrained', 'Frightened',
  'Poisoned', 'Stunned'];

const openRows = new Set();   // whose further controls are open, on this screen
let typingHp = null;          // whose hit points are being typed

/** Three claw marks for a foe, an open hand's worth of dots for a friend. */
function sideMark(c) {
  const mark = s('svg', { viewBox: '0 0 24 24', width: 22, height: 22, 'aria-hidden': 'true',
    class: `side-mark is-${c.side === 'enemy' ? 'foe' : 'friend'}` });
  mark.append(c.side === 'enemy'
    ? s('path', { d: 'M4 3c3 5 4 11 3 18 3-6 3-13-1-18zM10 2c3 6 4 13 2 20 4-6 4-14 0-20zM16 3c3 5 4 11 2 18 4-6 4-13 0-18z' })
    : s('path', { d: 'M12 2l8 3v6c0 5-3 9-8 11-5-2-8-6-8-11V5z' }));
  return mark;
}

/**
 * Hit points as a bar the DM can take hold of. The bar is the slider; the
 * number is a button that turns into a field. Neither puts a number field in
 * front of the damage box until it is asked for.
 */
function hpCell(c, b, set, redraw) {
  const cell = el('div', { class: 'c-hp' });
  const words = (v) => `${v}/${c.hpMax}`;
  const fill = el('span', { class: `hp-fill is-${b}` });
  const track = el('div', { class: 'hp-track' }, fill);
  let ed = null;
  const paint = () => {
    const v = ed ? ed.value() : c.hp;
    fill.style.width = `${c.hpMax ? Math.max(0, Math.min(100, (v / c.hpMax) * 100)) : 0}%`;
    if (ed) figure.textContent = `${words(v)}${c.temp ? ` (+${c.temp})` : ''}`;
  };
  const figure = el('button', {
    class: `hp-figure mono hp-${b}`, type: 'button', 'data-keep': `hp-figure:${c.id}`,
    title: 'Type the hit points',
    onClick: () => { typingHp = c.id; redraw(); },
  }, `${words(c.hp)}${c.temp ? ` (+${c.temp})` : ''}`);
  ed = editor(`stage-hp/${state.fightId || ''}/${c.id}`, {
    row: c, value: c.hp, target: track, dragOnly: true, text: words, changed: () => paint(),
    toValue: (ev) => {
      const box = track.getBoundingClientRect();
      return ((ev.clientX - box.left) / (box.width || 1)) * c.hpMax;
    },
    edit: { min: 0, max: Math.max(c.hpMax, c.hp), step: 1, label: () => `${c.name} hit points`,
      valueText: (_, v) => `${v} of ${c.hpMax}`, onCommit: (_, v) => { if (typingHp === c.id) typingHp = null; set(v); } },
  });
  const typing = typingHp === c.id;
  if (typing) {
    const done = () => { if (typingHp === c.id) { typingHp = null; redraw(); } };
    ed.input.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === 'Escape') queueMicrotask(done); });
    ed.input.addEventListener('blur', () => setTimeout(() => { if (ed.input.isConnected) done(); }, 0));
    queueMicrotask(() => {
      if (ed.input.isConnected && document.activeElement !== ed.input) { ed.input.focus(); ed.input.select(); }
    });
  }
  cell.append(track, typing ? ed.input : figure, ed.word);
  paint();
  return cell;
}

/** A number somebody typed, or null when it is none. */
const wholeNumber = (typed) => (typed === null || String(typed).trim() === ''
  || !Number.isFinite(Number(typed)) ? null : Math.round(Number(typed)));

/** Where they come in the order. For the DM it is a button: a tap types it. */
function initCell(c, redraw, readOnly) {
  const says = c.init === null || c.init === undefined ? '--' : String(c.init);
  if (readOnly) return el('span', { class: 'c-init mono' }, says);
  return el('button', {
    class: 'c-init mono', type: 'button', 'data-keep': `init:${c.id}`,
    'aria-label': `Initiative for ${c.name}: ${c.init ?? 'not rolled'}`,
    title: { dm: 'Typed by you', player: 'Rolled by the player' }[c.initBy] || 'Type the initiative',
    onClick: async () => {
      const typed = await sheetPrompt({
        title: `Initiative for ${c.name}`, type: 'number', value: c.init ?? '',
        label: state.started ? 'Their number in the order' : 'Their number. Leave it empty to have it rolled.',
      });
      if (typed === null) return;
      setInitiative(c.id, wholeNumber(typed));
      redraw();
    },
  }, says);
}

/** Exhaustion has levels, so it is counted and not switched. */
function exhaustionRow(c, redraw, notSaved) {
  const level = c.exhaustion || 0;
  const step = (by, sign, says) => el('button', {
    class: 'act ghost small', type: 'button', 'data-keep': `tired${by}:${c.id}`,
    'aria-label': `${says} exhaustion for ${c.name}`, disabled: by < 0 ? level <= 0 : level >= 6,
    onClick: () => {
      changeHeroExhaustion(c.id, by).then((now) => {
        if (now === 6 && by > 0) toast(`${c.name} dies: exhaustion level 6`, 'bad');
        redraw();
      }, notSaved);
    },
  }, sign);
  return el('div', { class: 'btnrow c-tired', role: 'group', 'aria-label': `Exhaustion for ${c.name}` },
    el('span', {}, 'Exhaustion'), step(-1, '−', 'Less'),
    el('strong', { class: 'mono' }, String(level)), step(1, '+', 'More'));
}

/** The amount, rising off the bar it changed. Nothing where the number is hidden. */
function floatDelta(c) {
  if (c.hpHidden) return null;
  const was = lastHp.get(c.id);
  lastHp.set(c.id, c.hp);
  if (was === undefined || was === c.hp || !Number.isFinite(c.hp)) return null;
  const by = c.hp - was;
  return el('span', { class: `hp-float ${by < 0 ? 'is-hurt' : 'is-healed'}`, 'aria-hidden': 'true' },
    `${by < 0 ? '\u2212' : '+'}${Math.abs(by)}`);
}

/** The effects on one of them that end by themselves, in words. */
function effectsLine(c) {
  const mine = state.timers.filter((t) => t.on === c.id && !isLeftover(t));
  if (!mine.length) return null;
  return el('div', { class: 'muted c-effects' },
    mine.map((t) => `${t.name} ${rules3.timerWords(t, (id) => (id === c.id ? null : nameOf(id)), upId())}`).join(' · '));
}

// What a foe rolled for a skill, by row. Like its attacks it is on this screen
// only: snapshot() sends the rows, and this is in none of them, nor in the Story.
const foeChecks = new Map();

/** What a foe with a stat block notices, and the skills the DM can roll for it. */
function foeSkills(c, stat, redraw) {
  const able = Object.keys(SKILLS).filter((s) => rules3.skillMod(stat, s) !== null);
  if (!able.length) return null;
  const go = (skill) => {
    const own = ownRoll(c, rules3.skillMod(stat, skill), 'check', `check:${SKILLS[skill]}`, `check:${skill}`);
    foeChecks.set(c.id, { skill, r: rollOwn(own, {}, cryptoRng('monster')) });
    redraw();
  };
  const listed = able.filter((s) => String(stat.skills || '').toLowerCase().includes(s));
  const row = el('div', { class: 'btnrow c-skills', role: 'group', 'aria-label': `Skills of ${c.name}` },
    el('span', {}, `Passive Perception ${rules3.passiveOf(stat, 'perception')}`),
    listed.map((s) => el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Roll ${title(s)} for ${c.name}`,
      onClick: () => go(s) }, `${title(s)} ${sign(rules3.skillMod(stat, s))}`)),
    el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Roll another skill for ${c.name}`, onClick: async () => {
      const skill = await actionSheet({ title: `Which skill does ${c.name} use?`,
        actions: able.filter((s) => !listed.includes(s)).map((s) => ({ id: s, label: `${title(s)} ${sign(rules3.skillMod(stat, s))}` })) });
      if (skill) go(skill);
    } }, listed.length ? 'Another skill' : 'Roll a skill'));
  const last = foeChecks.get(c.id);
  if (!last) return row;
  const { skill, r } = last;
  const how = r.advantage ? ' with advantage' : r.disadvantage ? ' with disadvantage' : '';
  return el('div', {}, row, el('ul', { class: 'behind-list', 'aria-live': 'polite' }, el('li', {}, el('strong', { class: 'mono' }, String(r.total)),
    ` ${title(skill)}: d20 ${r.faces.length > 1 ? `${r.faces.join(' and ')}, took ${r.nat}` : r.nat}${how}${r.mod ? ` ${sign(r.mod)}` : ''}${addedWords(r.added)}. Only you see it.`)));
}

function combatantRow(c, index, redraw, { readOnly = false, mine = null, characters = [], desk = null,
  sources = null, monsters = [] } = {}) {
  const active = state.started && index === state.turn;
  // `hpHidden` arrives from the server on a redacted record. Reading c.hp
  // there would compare undefined and quietly call everything down.
  const down = c.hpHidden ? band(c) === 'down' : c.hp <= 0;
  const yours = readOnly && mine && c.characterId && mine.has(c.characterId);
  // The seat's colour, when the table gave this character's owner one.
  // "Yours" keeps the accent - knowing which line is YOU outranks decor.
  const seat = c.kind === 'pc' ? session.colourOf(c.characterId) : null;
  // Did this one's band just cross? The last render's band is the memory;
  // a crossing into bloodied flashes, into down alarms - and on the DM's
  // own screen, going down is also heard.
  const b = band(c);
  const was = lastBands.get(c.id);
  lastBands.set(c.id, b);
  const crossed = Boolean(was) && was !== b;
  if (crossed && b === 'down' && !readOnly) sfx.play('downed');
  // State as classes, never inline colour: the sweep, the flash and the
  // alarm are CSS, and CSS cannot animate what it cannot select.
  const look = classOf(heroOf(c, characters));
  const row = el('div', {
    class: 'combatant' + (active ? ' is-active' : '') + (down ? ' is-down' : '')
      + (yours ? ' is-yours' : '')
      + (c.id === sweepId ? ' turn-sweep' : '')
      + (crossed && b === 'bloodied' ? ' just-bloodied' : '')
      + (crossed && b === 'down' ? ' just-down' : ''),
    dataset: seat ? { colour: seat } : {},
    ...(active ? { 'aria-current': 'true' } : {}),
  });
  if (seat && !yours) row.style.setProperty('--seat', seat);

  row.append(initCell(c, redraw, readOnly));
  row.append(el('span', { class: 'c-mark' }, (look && crest(look, { size: 24 })) || sideMark(c)));

  const who = el('div', { class: 'c-who' });
  const name = el('strong', {}, `${c.name}${down ? ' (down)' : ''}${yours ? ' - you' : ''}`);
  // On the DM's one screen a name opens the small menu (row-menu.js).
  who.append(desk?.menu ? el('button', { class: 'c-name', type: 'button', 'data-who': c.id, 'data-keep': `who:${c.id}`, 'data-press': `who|${state.fightId}|${c.id}`, 'aria-haspopup': 'menu' }, name) : name);
  // Whose side this line fights on. Heroes are always allies; anything else can
  // be flipped - the summoned bear and the charmed guard fight FOR the party.
  if (c.kind !== 'pc') {
    const ally = c.side === 'ally';
    who.append(el(readOnly ? 'span' : 'button', {
      class: `chip${ally ? ' ok' : ''}`, ...(readOnly ? {} : { type: 'button' }),
      title: readOnly ? '' : 'Tap to flip which side this one fights on',
      onClick: readOnly ? null : () => { toggleSide(c.id); redraw(); },
    }, ally ? 'ally' : 'foe'));
  }
  if (c.concentrating) {
    who.append(el('span', { class: 'chip warn', title: 'Concentrating' }, `conc: ${c.concentrating}`));
  }
  // What it is about to do, as the DM told the table.
  if (c.tell) who.append(el('span', { class: 'chip tell', title: 'What everyone can see coming' }, c.tell));
  if (!readOnly && c.dmNote) who.append(el('span', { class: 'chip', title: c.dmNote }, 'note'));
  if (!readOnly && c.reacted) who.append(el('span', { class: 'chip', title: 'Until their own turn begins' }, 'reaction used'));
  if (!readOnly && c.kind === 'pc' && !isLinked(c)) {
    who.append(el('span', { class: 'chip warn',
      title: 'Their saved sheet is gone, so changes here stay in this fight' }, 'no sheet'));
  }
  // On the DM's screen, show what the players are seeing instead - so
  // "hidden" is a visible state rather than something you have to remember.
  if (!readOnly && isShared() && state.started && !state.showMonsterHp && c.kind !== 'pc') {
    who.append(el('span', { class: 'muted fine c-seen',
      title: 'What players see while enemy hit points are hidden' },
    `players see: ${BAND_LABEL[b] || b}`));
  }
  if (!readOnly && isShared() && !state.started && c.kind !== 'pc') {
    who.append(el('span', { class: 'muted fine' }, 'players do not see this one yet'));
  }
  // A hero's numbers have it in them already. A row without a sheet is counted here.
  const hero = heroOf(c, characters);
  const laid = (hero ? hero.effects : state.effects?.[c.id]) || [];
  const now = fx && !hero ? fx.counted(c, laid) : c;
  const has = c.exhaustion
    ? [...now.conditions.filter((x) => x !== 'Exhaustion'), `Exhaustion\u00a0${c.exhaustion}`] : now.conditions || [];
  if (has.length) who.append(el('div', { class: 'muted c-conds' }, `Conditions: ${has.join(', ')}`));
  const stands = hero ? standingAt(getState().tableRules, hero.id, getState().ruleCounts) : [];
  if (stands.length) who.append(el('div', { class: 'muted c-stands' }, stands.join(', ')));
  const against = againstWords(now.conditions);
  if (against) who.append(el('div', { class: 'muted c-against' }, el('small', {}, against)));
  const effects = effectsLine(c);
  if (effects) who.append(effects);
  if (fx && laid.length) who.append(el('div', { class: 'c-given' }, fx.chips(laid, snapshot())));
  row.append(who);

  const ac = el('span', { class: 'c-ac mono' }, c.ac === undefined ? 'AC ?' : `AC ${now.ac}`);
  if (readOnly) {
    // HP, coloured by band, with temp shown separately so it is not mistaken
    // for real. Hidden, a band is the whole answer: no number was sent.
    row.append(el('div', { class: 'c-hp' }, c.hpHidden
      ? el('span', { class: `mono band-${b}` }, BAND_LABEL[b] || b)
      : el('span', { class: `mono hp-${b}` }, `${c.hp}/${c.hpMax}${c.temp ? ` (+${c.temp})` : ''}`),
    floatDelta(c)), ac);
    return row;
  }

  // One field, two buttons: the fastest form of "the ogre hits for 13".
  const amount = el('input', {
    type: 'number', value: '', placeholder: '0', 'aria-label': `Amount for ${c.name}`,
    'data-keep': `amount:${c.id}`,
  });

  // Damage TYPE, without which none of the mitigation below can happen.
  // applyTo has always taken one and the ribbon never passed it, so
  // mitigate() returned early on every single hit and a fire-resistant
  // creature took the full number - while this function's own docstring
  // and the README both said resistance was applied. Untyped stays the
  // default, so the two-tap flow is exactly as fast as it was; a type is
  // there for the hits where it changes the answer.
  const dmgType = el('select', {
    'aria-label': `Damage type for ${c.name}`,
    'data-keep': `type:${c.id}`,
  }, el('option', { value: '' }, 'untyped'),
  ...DAMAGE_TYPES.map((t) => el('option', { value: t }, t)));

  const linked = isLinked(c);
  /** One blow or one healing, saved and then told. */
  const change = (delta, type = null, crit = false) => blow(c.id, delta, type, { crit }).then(redraw);
  const crit = critTick(linked && hero ? derive(hero, sources) : null, c.name, `crit:${c.id}`);
  const notSaved = (err) => {
    toast(String(err.message || err), 'bad');
    redraw();
  };
  const apply = (mult) => {
    const n = Number(amount.value);
    if (!n) return;
    // Healing has no damage type, whatever the picker happens to say.
    const type = mult < 0 ? (dmgType.value || null) : null;
    amount.value = '';
    dmgType.value = '';   // the type belonged to that hit, not to the next
    change(mult * Math.abs(n), type, crit.take() && mult < 0).catch(notSaved);
  };

  // Setting the bar is a blow or a healing of the difference, so it is saved
  // and told like any other. Temporary hit points go first, as they always do.
  const hp = hpCell(c, b, (v) => {
    const now = state.combatants.find((x) => x.id === c.id) || c;
    if (v === now.hp) return null;
    return change(v < now.hp ? v - now.hp - (now.temp || 0) : v - now.hp)
      .catch((err) => { notSaved(err); throw err; });
  }, redraw);
  const rose = floatDelta(c);
  if (rose) hp.append(rose);
  row.append(hp, ac);

  // What wants an answer stands in the line, and what is only held under More.
  const note = heldNote(c, characters, redraw, notSaved);
  const asks = !c.concentrating || savesDue(asHolder(c)).length > 0;

  const open = openRows.has(c.id);
  const more = el('div', { class: 'c-more', hidden: !open });
  const toggle = el('button', {
    class: 'act ghost small', 'aria-expanded': String(open), 'data-keep': `more:${c.id}`,
    'aria-label': `Conditions and more for ${c.name}`,
    onClick: () => {
      const now = !openRows.has(c.id);
      if (now) openRows.add(c.id); else openRows.delete(c.id);
      more.hidden = !now;
      toggle.setAttribute('aria-expanded', String(now));
    },
  }, 'More');
  row.append(el('div', { class: 'c-act', 'data-press': `blow|${state.fightId}|${c.id}` }, amount, dmgType,
    el('button', { class: 'act small', 'data-keep': `hit:${c.id}`, onClick: () => apply(-1) }, 'Hit'),
    el('button', { class: 'act ghost small', 'data-keep': `heal:${c.id}`, onClick: () => apply(+1) }, 'Heal'),
    toggle, crit.node));
  if (note && asks) row.append(note);
  // What this one can do, and what it has left: on the line while it is up,
  // under More for the rest of the round.
  const extra = desk?.row(c, { active, characters, sources, monsters, redraw, notSaved }) || {};
  if (extra.now) row.append(extra.now);

  const names = (CONDITIONS || []).map((x) => (typeof x === 'string' ? x : x.name));
  const list = names.length ? names : COMMON;
  const conds = el('div', { class: 'btnrow' });
  for (const name of list.filter((n) => COMMON.includes(n)
    || (now.conditions.includes(n) && !(linked && n === 'Exhaustion')))) {
    const on = now.conditions.includes(name);
    const from = on ? bringing(laid, name) : [];
    const own = linked ? hero?.conditions?.includes(name) : c.conditions.includes(name);
    conds.append(el('button', {
      class: `act ${on ? '' : 'ghost '}small`, 'aria-pressed': String(on),
      onClick: async () => {
        if (from.length) {
          const m = await needEffects();
          if (!await m.takeOffWith(name, linked ? { hero: c.characterId } : { row: c.id }, laid, ownRows())) return;
          if (isShared()) await hearFight();
          if (!own) { redraw(); return; }
        }
        if (linked) { setHeroCondition(c.id, name, !on).then(redraw, notSaved); return; }
        toggleCondition(c.id, name); redraw();
      },
    }, from.length ? `${name}, from ${inWords(from.map((e) => e.name))}` : name));
  }
  for (const own of fx?.keptEffects() || []) {
    const on = fx.keptOn(own, laid).length > 0;
    const who = linked ? { hero: c.characterId } : { row: c.id };
    conds.append(el('button', { class: `act ${on ? '' : 'ghost '}small`, type: 'button', 'aria-pressed': String(on), title: own.says || null, 'data-keep': `own:${c.id}:${own.name}`,
      onClick: async () => {
        try {
          if (isShared()) await publish();
          await (on ? fx.endKept(own, who, laid, ownRows()) : fx.giveKept(own, who, ownRows()));
          if (isShared()) await hearFight();
          redraw();
        } catch (err) { notSaved(err); }
      } }, own.name));
  }
  conds.append(el('span', { class: 'c-gap' }), el('button', {
    class: 'act ghost small',
    'aria-label': `Set concentration for ${c.name}`, title: 'What they are concentrating on',
    onClick: async () => {
      const what = await sheetPrompt({
        title: 'Concentration',
        label: 'Concentrating on what? (blank to clear)',
        value: c.concentrating || '',
      });
      if (what === null) return;
      if (linked) {
        await import('../combat/focus.js').then((m) => changeHeld(c.id, m.byHand(what))).catch(notSaved);
      } else setConcentration(c.id, what);
      redraw();
    },
  }, 'conc'), el('button', {
    class: 'act ghost small', 'aria-label': `Temporary hit points for ${c.name}`,
    title: 'Temporary hit points',
    onClick: async () => {
      const n = wholeNumber(await sheetPrompt({
        title: `Temporary hit points for ${c.name}`, type: 'number', value: c.temp || '',
        label: 'How many? The higher number stays. 0 takes them away.',
      }));
      if (n === null) return;
      await setTemp(c.id, n).then((now) => {
        if (now > n && n > 0) toast(`${c.name} keeps the ${now} they had`, 'ok');
      }, notSaved);
      redraw();
    },
  }, 'temp HP'), el('button', {
    class: 'act ghost small', 'aria-label': `Take ${c.name} out of the fight`,
    title: 'Take them out of the fight',
    onClick: () => {
      remove(c.id);
      // The last one out ends it. An empty round four is nobody's fight.
      if (state.started && !state.combatants.length) endFight().then(redraw);
      redraw();
    },
  }, '×'));
  more.append(conds);
  const stat = c.kind === 'pc' ? null : desk?.statOf(c, monsters);
  const skills = stat && foeSkills(c, stat, redraw);
  if (skills) more.append(skills);
  if (extra.more) more.append(...extra.more);
  if (note && !asks) more.append(note);
  if (fx && laid.length) more.append(fx.rowPanel(c, snapshot(), { rows: ownRows(), act: true, redraw: () => (isShared() ? hearFight().then(redraw) : redraw()) }) || '');
  more.append(el('button', { class: 'act ghost small', 'data-keep': `give:${c.id}`, 'aria-label': `Give ${c.name} an effect`,
    onClick: () => giveEffect([linked ? { hero: c.characterId } : { row: c.id }]) }, 'Give an effect'));
  if (linked) more.append(exhaustionRow(c, redraw, notSaved));
  row.append(more);

  // What this creature actually shrugs off. Without it the picker is a
  // guess: the defences live in the statblock, which is not on this screen.
  const defences = [];
  if (now.resistances?.length) defences.push(`resists ${now.resistances.join(', ')}`);
  if (now.immunities?.length) defences.push(`immune to ${now.immunities.join(', ')}`);
  if (c.vulnerabilities?.length) defences.push(`vulnerable to ${c.vulnerabilities.join(', ')}`);
  if (defences.length) who.append(el('div', { class: 'muted c-defs' }, defences.join(' · ')));
  return row;
}
