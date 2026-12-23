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
 * table clears it. Monster hit points are withheld from players by default -
 * and withheld by the SERVER, not by this renderer, because a number hidden in
 * the UI is still a number sitting in the payload.
 */

import { el, esc, getState, setState, toast } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { applyDamage, DAMAGE_TYPES, settleDeathSaves } from '../../core/engine.js';
import { sheetPrompt } from '../../ui/kit.js';
import { d20 } from '../../core/dice.js';
import { instantiate } from '../../sim/encounter.js';
import { cryptoRng } from '../../core/rng.js';
import { log, setContext } from '../../core/events.js';
import { CONDITIONS, CR_XP, fightDifficulty } from '../../core/rules2024.js';
import { changeRecord, db, CLIENT_ID } from '../../core/db.js';
import * as session from '../../core/session.js';
import * as sfx from '../../core/sfx.js';
import { show as showMoment, roundMoment } from '../../ui/moments.js';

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
  // Which fight this is, from initiative to the end. Two fights in one night
  // both have a round one.
  fightId: null,
  // Who left it before it ended: the dead goblin a DM tidied away still
  // counts towards how hard it was and how it went.
  gone: [],
};

/** The one shared encounter. A table runs one fight at a time. */
export const SHARED_ID = 'current';

let seq = 0;
const nextId = () => `c${(seq += 1)}`;

export function reset() {
  state.combatants = [];
  state.round = 0;
  state.turn = 0;
  state.started = false;
  state.fightId = null;
  state.gone = [];
  lastBands.clear();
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
let sweepId = null;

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
    sfx.play('round');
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
    fightId: state.fightId,
    gone: state.gone,
    combatants: state.combatants.map(({ stat, ...rest }) => rest),
  };
}

/** Replace local state with what the server has. */
export function adopt(record) {
  if (!record) return false;
  state.combatants = Array.isArray(record.combatants) ? record.combatants : [];
  state.round = record.round || 0;
  state.turn = record.turn || 0;
  state.started = Boolean(record.started);
  state.showMonsterHp = Boolean(record.showMonsterHp);
  state.fightId = record.fightId || null;
  state.gone = Array.isArray(record.gone) ? record.gone : [];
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
  c.concentrating = (what || '').trim() || null;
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
 * a token must never leave the map no matter what a drag reports.
 */
export function setTokenPosition(id, x, y) {
  const c = state.combatants.find((v) => v.id === id);
  if (!c) return;
  c.x = Math.min(1, Math.max(0, Number(x) || 0));
  c.y = Math.min(1, Math.max(0, Number(y) || 0));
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
  'conditions', 'concentrating', 'resistances', 'immunities']);

/**
 * The fight as something to compare. A hero's own numbers are left out: they
 * are saved in the hero. A second Stage tab that only heard about a hit on a
 * phone used to find its fight "changed", and sent its own old turn.
 */
function fightKey(snap) {
  return JSON.stringify(snap, function part(k, v) {
    return HERO_FIELDS.has(k) && isLinked(this) ? undefined : v;
  });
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
 * `moved`: the other window's fight is the one on this screen now.
 */
export async function publish({ quiet = false } = {}) {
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
  // Skip a write that would change nothing. Callers publish after every redraw
  // - including tab switches - and each redundant write bumps the revision and
  // wakes every client at the table for no reason.
  if (!sending && !unsent()) return { ok: true, unchanged: true };
  if (sending) { sendAgain = true; return sending; }
  const mine = unsent();
  sending = send();
  try {
    const out = await sending;
    if (out.moved && mine && !quiet) {
      toast('The fight was changed in another window and is shown as it is now. '
        + 'Your last step was not kept: do it again if you still want it.', 'warn');
    }
    return out;
  } finally { sending = null; }
}

/**
 * One write, on top of the fight it was made from. Every write is numbered,
 * and the server compares the number: a fight older than the one it holds is
 * answered with 409, never written over it.
 */
async function put(fight) {
  const body = { ...fight, edit: (base?.edit || 0) + 1, by: CLIENT_ID };
  try {
    return await db.put('encounters', body, base || {}, { check: true });
  } catch (err) {
    // Nothing there yet, and we did not think there was: this is the first.
    if (err.status === 404 && !base) return db.put('encounters', body);
    // Our own last write landed and only the answer was lost: go on from it.
    if (err.stored?.by === CLIENT_ID && err.stored.edit === body.edit) {
      base = err.stored;
      return put(fight);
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
      settled = sent;
    } while (sendAgain && unsent());
    clearTimeout(retryTimer);
    setTrouble(null);
    return { ok: true };
  } catch (err) {
    if (err.moved) {
      clearTimeout(retryTimer);
      settleAndTell(err.stored);
      setTrouble(null, { quiet: true });
      return { ok: false, moved: true };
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

/**
 * Read the shared encounter, if there is one. Throws when it cannot be read:
 * null means there is no fight, and a caller that is told null will say so.
 */
export async function pull() {
  if (!isShared()) return null;
  return await db.get('encounters', SHARED_ID) || null;
}

/**
 * The DM's catch-up when the Stage opens: take over the shared fight.
 *
 * Skipped while a send is failing, because then THIS copy is the newer one
 * and adopting would throw away every hit since. When the read itself fails,
 * publishing is held until one succeeds; `onReady` fires when it does.
 */
export async function recover(onReady = () => {}) {
  if (sending) await sending;
  if (hasUnsent()) { publish(); return; }
  try {
    const shared = await pull();
    if (shared) settle(shared);
    else { base = null; settled = null; }
    if (unread) { unread = false; clearTimeout(retryTimer); setTrouble(null); }
  } catch {
    unread = true;
    setTrouble('The shared fight could not be read, so nothing here is sent to players yet');
    retryLater(async () => {
      await recover(onReady);
      if (!unread) onReady();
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
 * Add to the fight from a screen that is not the Stage. The Stage opens by
 * reading the shared fight, so what is added has to be in that one first:
 * read it, add, and send. False when it could not be read, and nothing was
 * added. A send that fails is retried, and the Stage says so.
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
  if (!state.started) return combatant;
  if (combatant.init === null) {
    combatant.init = d20({ mod: combatant.initMod, rng: cryptoRng('init') }).total;
  }
  // Sorting renumbers everybody, so the marker rides across by identity.
  keepTurn(sort);
  return combatant;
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
    concentrating: d.concentration || null,
    resistances: d.resistances || [],
    immunities: d.immunities || [],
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
    initMod: d.initiative,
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

/**
 * Put every hero's own numbers in their row. Called before each draw, on the
 * DM's screen and on a phone, so a fight saved before heroes were linked, a
 * new maximum or a potion drunk on the couch all show without anyone asking.
 *
 * A hero deleted mid-fight keeps the last numbers seen. The row is then the
 * only place they exist, and the DM can still play it or take it out.
 */
export function followHeroes(characters, sources) {
  saved = new Set((characters || []).map((ch) => ch.id));
  rules = sources;
  for (const c of state.combatants) {
    const ch = c.kind === 'pc' && (characters || []).find((x) => x.id === c.characterId);
    if (ch) Object.assign(c, heroNumbers(ch, derive(ch, sources)));
  }
}

const isLinked = (c) => c.kind === 'pc' && saved.has(c.characterId);

/**
 * One blow or one healing on a hero's record. The only rule there is: the
 * sheet, the ribbon and the DM's Hit all come through here, so resistance is
 * applied once whoever pressed the button. Returns { hero, res }.
 */
export function strikeHero(hero, sources, delta, damageType = null) {
  const d = derive(hero, sources);
  const res = applyDamage(
    { hp: d.hp, hpMax: d.hp.max, temp: d.hp.temp, concentrating: d.concentration },
    delta,
    { name: d.name, damageType, resistances: d.resistances, immunities: d.immunities },
  );
  const next = { ...hero, hp: { ...hero.hp, current: res.hp, temp: res.temp } };
  if (res.hp === 0) {
    // At nothing, concentration ends. There is no save to ask for.
    if (hero.concentration) next.concentration = null;
    res.concentrationDc = null;
  }
  const took = res.events.find((e) => e.type === 'damage_taken')?.payload;
  res.failedSave = Boolean(took && d.hp.current === 0 && took.amount > took.absorbed);
  if (res.failedSave) {
    // Hurt while down is a failed death save, and a stable hero is dying again.
    const ds = hero.deathSaves || {};
    next.deathSaves = ds.successes >= 3 ? { successes: 0, failures: 1 }
      : { successes: ds.successes || 0, failures: Math.min(3, (ds.failures || 0) + 1) };
  }
  return { hero: settleDeathSaves(next), res };
}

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
 * Monster defences are prose, not arrays.
 *
 * The compendium stores them as written: "Bludgeoning, Lightning, Piercing,
 * Slashing" for resistances, and for immunities a semicolon separates damage
 * types from CONDITION immunities - "Poison, Thunder; Exhaustion, Grappled".
 * mitigate() wants damage types only, so the tail is dropped here rather than
 * being passed along to be silently ignored.
 */
export function parseDefences(value) {
  if (!value) return [];
  if (Array.isArray(value)) return value.map((s) => String(s).toLowerCase());
  return String(value)
    .split(';')[0]
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);
}

/**
 * Add monsters. Several of the same kind become separate combatants with
 * their own HP, because "goblin 3 is bloodied" is the whole point.
 */
export function addMonsters(monster, count = 1) {
  const rng = cryptoRng('runner');
  for (let i = 0; i < count; i += 1) {
    const m = instantiate(monster, i, rng);
    admit({
      id: nextId(),
      kind: 'monster',
      monsterId: monster.id,
      xp: monster.xp || CR_XP[monster.cr] || 0,
      // Number from the BASE name. instantiate() already appends an index for
      // everything past the first, so reusing its name gave "Goblin Warrior 3 3"
      // - and left the first one unnumbered while its siblings were numbered.
      name: count > 1 ? `${monster.name} ${i + 1}` : monster.name,
      side: 'enemy',
      concentrating: null,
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
      resistances: parseDefences(monster.resistances),
      immunities: parseDefences(monster.immunities),
      stat: monster,
      notes: '',
    });
  }
}

export function addCustom({ name, ac = 12, hp = 10, initMod = 0 }) {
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
    conditions: [], resistances: [], immunities: [], notes: '',
  });
}

export function remove(id) {
  const c = state.combatants.find((x) => x.id === id);
  // Untouched is a slip of the hand; hurt or down was part of the fight.
  if (state.started && c && (c.kind === 'pc' || c.hp < c.hpMax)) {
    state.gone.push({ side: c.side, kind: c.kind, level: c.level, xp: c.xp, hp: c.hp });
  }
  keepTurn(() => {
    state.combatants = state.combatants.filter((c) => c.id !== id);
  });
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
  for (const c of state.combatants) {
    if (c.init === null) c.init = d20({ mod: c.initMod, rng }).total;
  }
  sort();
  state.round = 1;
  state.turn = 0;
  state.started = true;
  state.fightId = `f-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  state.gone = [];
  syncFightMood();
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
  const isDown = (c) => (c.hp ?? 0) <= 0;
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
    unrated: foes.filter((c) => !c.xp).length,
    difficulty: fightDifficulty(xp, party.map((c) => c.level).filter(Boolean)),
  };
}

/** Over: write down how it went, then clear it here and on every phone. */
export function endFight() {
  if (state.started) {
    log('encounter_end', fightReport(), { characterId: null }).catch(() => {
      toast('How the fight ended could not be saved to the Story', 'bad');
    });
  }
  return clearShared();
}

export function sort() {
  state.combatants.sort((a, b) => (b.init ?? -99) - (a.init ?? -99)
    || (b.initMod - a.initMod)
    || a.name.localeCompare(b.name));
}

export function nextTurn() {
  if (!state.combatants.length) return;
  state.turn += 1;
  if (state.turn >= state.combatants.length) {
    state.turn = 0;
    state.round += 1;
  }
}

export function prevTurn() {
  if (!state.combatants.length) return;
  state.turn -= 1;
  if (state.turn < 0) {
    state.turn = state.combatants.length - 1;
    state.round = Math.max(1, state.round - 1);
  }
}

/**
 * Apply damage (negative) or healing (positive) to one combatant.
 *
 * Routed through the engine so temporary HP is spent first and resistance is
 * halved - by hand, both are routinely missed.
 */
export function applyTo(id, delta, damageType = null) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return null;
  const res = applyDamage(
    // concentrating rides along: the engine already computes the save DC
    // (max of 10 and half the raw damage), and the runner stripping this
    // field was the one reason the shared fight never asked for the save.
    { hp: { current: c.hp }, hpMax: c.hpMax, temp: c.temp,
      concentrating: c.concentrating },
    delta,
    { name: c.name, damageType,
      resistances: c.resistances, immunities: c.immunities },
  );
  c.hp = res.hp;
  c.temp = res.temp;
  // At 0 HP concentration simply ENDS - there is no save to ask for. The
  // model enforces the rule so every screen inherits it; without this, the
  // save toast fired and was instantly overwritten by "is down".
  if (res.downed && c.concentrating) c.concentrating = null;
  return outcome(res, delta);
}

/** What the screen and the Story need to know about one press of Hit or Heal. */
function outcome(res, delta) {
  const landed = res.events.find((e) => e.type === 'damage_taken');
  return {
    landed: landed ? landed.payload.amount : Math.abs(delta),
    mitigation: landed?.payload.mitigation || null,
    downed: res.downed,
    failedSave: Boolean(res.failedSave),
    concentrationDc: res.downed ? null : (res.concentrationDc || null),
  };
}

/** applyTo() for a hero with a record: resolves once the record is saved. */
export async function applyToHero(id, delta, damageType = null) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return null;
  let res = null;
  await changeHero(c, (hero) => {
    const out = strikeHero(hero, rules, delta, damageType);
    res = out.res;
    return out.hero;
  });
  return outcome(res, delta);
}

/** Give or take one condition, whichever the DM saw when they pressed. */
export async function setHeroCondition(id, condition, on) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return;
  let moved = false;
  await changeHero(c, (hero) => {
    const had = (hero.conditions || []).filter((x) => x !== condition);
    moved = on !== (hero.conditions || []).includes(condition);
    return moved ? { ...hero, conditions: on ? [...had, condition] : had } : hero;
  });
  if (moved) {
    await log(on ? 'condition_gained' : 'condition_cleared', { condition },
      { characterId: c.characterId });
  }
}

export function toggleCondition(id, condition) {
  const c = state.combatants.find((x) => x.id === id);
  if (!c) return;
  c.conditions = c.conditions.includes(condition)
    ? c.conditions.filter((x) => x !== condition)
    : [...c.conditions, condition];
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

const sign = (n) => `${n >= 0 ? '+' : ''}${n}`;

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
  readOnly = false, mine = null }) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' },
    readOnly ? 'The fight' : 'Encounter'));
  followHeroes(characters, sources);
  // Once per render, before any row: which row just became active, and
  // whether the round has turned.
  noteTurn();

  if (readOnly) {
    if (!state.combatants.length) {
      panel.append(el('h3', {}, 'No fight running'));
      panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
        'When the DM starts an encounter it appears here, with the turn '
        + 'order and whose turn it is.'));
      return panel;
    }
    const current = state.combatants[state.turn];
    panel.append(el('h3', {}, state.started
      ? `Round ${state.round}${current ? ` - ${current.name}'s turn` : ''}`
      : `${state.combatants.length} in the fight - initiative not rolled`));
    if (!state.showMonsterHp) {
      panel.append(el('p', { class: 'muted', style: 'font-size:12px' },
        'The DM is keeping enemy hit points hidden. You see how hurt they '
        + 'look, which is what you would see from where you are standing.'));
    }
    for (const [i, c] of state.combatants.entries()) {
      panel.append(combatantRow(c, i, redraw, { readOnly: true, mine }));
    }
    return panel;
  }

  // --- headline first: what is happening ------------------------------
  // The screen reads top to bottom in the order a fight is run: where we
  // are, then the action that fits this moment, then the list, then adding.
  // A Roll Initiative button above an empty list was the old order, and it
  // put the one control you could not use yet in the most prominent spot.
  const empty = !state.combatants.length;
  if (state.started) {
    const current = state.combatants[state.turn];
    panel.append(el('h3', {},
      `Round ${state.round}${current ? ` — ${current.name}'s turn` : ''}`));
  } else if (empty) {
    panel.append(el('h3', {}, 'No fight yet'));
    panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
      'Add the party and the monsters below, then roll initiative. Damage '
      + 'goes through the same engine as everything else, so resistances '
      + 'are applied for you.'));
  } else {
    panel.append(el('h3', {}, `${state.combatants.length} in the fight`));
    panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
      'Roll initiative when everyone is in.'));
  }

  // --- controls that fit the moment ------------------------------------
  const controls = el('div', { class: 'btnrow' });
  if (!state.started && !empty) {
    controls.append(el('button', {
      class: 'act',
      onClick: () => {
        rollInitiative();
        const { xp, unrated, difficulty } = fightReport();
        log('encounter_start', { combatants: state.combatants.length, xp, unrated, difficulty },
          { characterId: null });
        redraw();
      },
    }, 'Roll initiative & start'));
  } else if (state.started) {
    controls.append(el('button', {
      class: 'act', onClick: () => { nextTurn(); redraw(); },
    }, 'Next turn'));
    controls.append(el('button', {
      class: 'act ghost', onClick: () => { prevTurn(); redraw(); },
    }, 'Back'));
  }
  if (!empty) {
    controls.append(el('button', {
      class: 'act ghost',
      onClick: () => {
        if (state.started && !window.confirm('End the encounter and clear everyone?')) return;
        // Shared as well as local: leaving a finished fight on the players'
        // screens is worse than not sharing it at all.
        endFight().then(redraw);
        redraw();
      },
    }, 'Clear'));
  }
  if (isShared()) {
    controls.append(el('button', {
      class: `act ${state.showMonsterHp ? '' : 'ghost'} small`,
      title: 'Whether players see enemy hit points as numbers or as a band',
      onClick: () => {
        state.showMonsterHp = !state.showMonsterHp;
        publish();
        redraw();
      },
    }, state.showMonsterHp ? 'Enemy HP: shown' : 'Enemy HP: hidden'));
  }
  if (controls.children.length) panel.append(controls);

  // --- the list --------------------------------------------------------
  for (const [i, c] of state.combatants.entries()) {
    panel.append(combatantRow(c, i, redraw));
  }


  // --- adding ----------------------------------------------------------
  panel.append(el('h3', { style: 'margin-top:18px' }, 'Add'));

  const addRow = el('div', { class: 'btnrow' });
  for (const ch of characters) {
    if (state.combatants.some((c) => c.characterId === ch.id)) continue;
    addRow.append(el('button', {
      class: 'act ghost small',
      onClick: () => { addCharacter(ch, sources); redraw(); },
    }, `+ ${ch.name || 'Unnamed'}`));
  }
  if (characters.length && characters.every(
    (ch) => state.combatants.some((c) => c.characterId === ch.id))) {
    addRow.append(el('span', { class: 'muted', style: 'font-size:12px' },
      'every character is already in'));
  }
  panel.append(addRow);

  // Monster search: type, pick, choose how many.
  const search = el('input', {
    type: 'text', placeholder: 'Add a monster by name...', 'data-keep': 'monster-search',
  });
  const results = el('div', { style: 'margin:6px 0' });
  const countInput = el('input', {
    type: 'number', min: '1', max: '20', value: '1', style: 'width:70px',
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
        class: 'act ghost small', style: 'margin:2px',
        onClick: () => {
          addMonsters(m, Math.max(1, Math.min(20, Number(countInput.value) || 1)));
          search.value = ''; countInput.value = '1'; results.innerHTML = '';
          redraw();
        },
      }, `${m.name} (CR ${m.cr})`));
    }
    if (!hits.length) results.append(el('span', { class: 'muted' }, 'nothing matches'));
  });

  const monsterRow = el('div', {
    style: 'display:flex;gap:8px;align-items:center;margin-top:8px',
  });
  monsterRow.append(el('span', { class: 'eyebrow' }, 'How many'));
  monsterRow.append(countInput);
  monsterRow.append(search);
  panel.append(monsterRow);
  panel.append(results);

  // Custom combatant, for the thing that is not in any book.
  const cName = el('input', { type: 'text', placeholder: 'Name', 'data-keep': 'custom-name' });
  const cAc = el('input', { type: 'number', value: '12', style: 'width:70px', 'data-keep': 'custom-ac' });
  const cHp = el('input', { type: 'number', value: '15', style: 'width:80px', 'data-keep': 'custom-hp' });
  const custom = el('div', {
    style: 'display:flex;gap:8px;align-items:center;margin-top:8px;flex-wrap:wrap',
  });
  custom.append(el('span', { class: 'eyebrow' }, 'Custom'));
  custom.append(cName);
  custom.append(el('span', { class: 'eyebrow' }, 'AC'));
  custom.append(cAc);
  custom.append(el('span', { class: 'eyebrow' }, 'HP'));
  custom.append(cHp);
  custom.append(el('button', {
    class: 'act ghost small',
    onClick: () => {
      if (!cName.value.trim()) return toast('Give it a name', 'warn');
      addCustom({ name: cName.value.trim(), ac: cAc.value, hp: cHp.value });
      cName.value = ''; cAc.value = '12'; cHp.value = '15';
      redraw();
      return null;
    },
  }, 'Add'));
  panel.append(custom);

  return panel;
}

// What a band looks like when the number is withheld.
const BAND_LABEL = { unhurt: 'Unhurt', hurt: 'Hurt', bloodied: 'Bloodied',
  down: 'Down' };

function combatantRow(c, index, redraw, { readOnly = false, mine = null } = {}) {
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
  const row = el('div', {
    class: 'combatant' + (active ? ' is-active' : '') + (down ? ' is-down' : '')
      + (c.id === sweepId ? ' turn-sweep' : '')
      + (crossed && b === 'bloodied' ? ' just-bloodied' : '')
      + (crossed && b === 'down' ? ' just-down' : ''),
    dataset: seat ? { colour: seat } : {},
    style: (yours ? 'border-left:3px solid var(--accent);padding-left:8px;'
      : seat ? `border-left:3px solid ${seat};padding-left:8px;` : ''),
  });

  const top = el('div', {
    style: 'display:flex;gap:10px;align-items:center;flex-wrap:wrap',
  });
  top.append(el('span', {
    class: 'mono', style: 'width:34px;font-weight:700',
  }, c.init === null || c.init === undefined ? '--' : String(c.init)));
  top.append(el('span', { class: 'chip' }, c.kind === 'pc' ? 'PC' : c.kind));
  // Whose side this line fights on. PCs are always allies; anything else can
  // be flipped - the summoned bear and the charmed guard fight FOR the party.
  if (c.kind !== 'pc') {
    const ally = c.side === 'ally';
    top.append(el('span', {
      class: `chip${ally ? ' ok' : ''}`,
      style: readOnly ? '' : 'cursor:pointer',
      title: readOnly ? '' : 'Tap to flip which side this one fights on',
      onClick: readOnly ? null : () => { toggleSide(c.id); redraw(); },
    }, ally ? 'ally' : 'foe'));
  }
  top.append(el('strong', { style: 'flex:1;min-width:140px' },
    `${c.name}${down ? ' (down)' : ''}${yours ? ' - you' : ''}`));
  if (c.concentrating) {
    top.append(el('span', { class: 'chip warn', style: 'font-size:10px' },
      `conc: ${c.concentrating}`));
  }
  if (!readOnly && c.kind === 'pc' && !isLinked(c)) {
    top.append(el('span', { class: 'chip warn', style: 'font-size:10px',
      title: 'Their saved sheet is gone, so changes here stay in this fight' }, 'no sheet'));
  }
  top.append(el('span', { class: 'mono', style: 'font-size:12px' }, `AC ${c.ac}`));

  if (c.hpHidden) {
    // No number to show, and none was sent. A band is the whole answer.
    top.append(el('span', {
      class: `mono band-${b}`, style: 'font-size:12px',
    }, BAND_LABEL[b] || b));
  } else {
    // HP, coloured by band, with temp shown separately so it is not
    // mistaken for real.
    top.append(el('span', {
      class: `mono hp-${b}`, style: 'font-weight:700',
    }, `${c.hp}/${c.hpMax}${c.temp ? ` (+${c.temp})` : ''}`));
    // On the DM's screen, show what the players are seeing instead - so
    // "hidden" is a visible state rather than something you have to remember.
    if (!readOnly && isShared() && !state.showMonsterHp && c.kind !== 'pc') {
      top.append(el('span', {
        class: 'chip', style: 'font-size:10px',
        title: 'What players see while enemy hit points are hidden',
      }, `players see: ${BAND_LABEL[band(c)] || band(c)}`));
    }
  }

  if (readOnly) {
    row.append(top);
    if (c.conditions?.length) {
      row.append(el('div', { class: 'muted', style: 'font-size:11px;margin-top:3px' },
        `Conditions: ${esc(c.conditions.join(', '))}`));
    }
    return row;
  }

  // One field, two buttons: the fastest form of "the ogre hits for 13".
  const amount = el('input', {
    type: 'number', value: '', placeholder: '0', style: 'width:66px',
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
    style: 'max-width:106px',
  }, el('option', { value: '' }, 'untyped'),
  ...DAMAGE_TYPES.map((t) => el('option', { value: t }, t)));

  const linked = isLinked(c);
  const apply = (mult) => {
    const n = Number(amount.value);
    if (!n) return;
    const delta = mult * Math.abs(n);
    // Healing has no damage type, whatever the picker happens to say.
    const type = mult < 0 ? (dmgType.value || null) : null;
    amount.value = '';
    dmgType.value = '';   // the type belonged to that hit, not to the next
    if (!linked) { landed(mult, applyTo(c.id, delta, type), n); return; }
    // Said and written down only once it is saved.
    applyToHero(c.id, delta, type).then((res) => landed(mult, res, n), notSaved);
  };
  const notSaved = (err) => {
    toast(String(err.message || err), 'bad');
    redraw();
  };
  const landed = (mult, res, n) => {
    if (res?.mitigation) {
      toast(`${c.name} is ${res.mitigation} — took ${res.landed}`, 'ok');
    }
    if (res?.concentrationDc) {
      toast(`${c.name} must make a DC ${res.concentrationDc} Constitution `
        + `save or lose ${c.concentrating}`, 'warn');
    }
    if (res?.downed) toast(`${c.name} is down`, 'bad');
    if (res?.failedSave) toast(`${c.name} was already down: one failed death save`, 'bad');
    sfx.play(mult < 0 ? 'hit' : 'heal');
    // Whose it was. A blow to the party is damage TAKEN, by that hero; one to
    // a foe is the table's, because nobody here knows which hand it came from.
    const ours = c.side !== 'enemy';
    const who = { characterId: c.characterId || (isShared() || ours ? null : undefined) };
    // `via: stage` marks the DM's own score, which replaces what the players
    // logged of the same blows (damage() in events.js). A linked hero has one
    // set of hit points, so a hit here and a hit on their phone are two blows
    // and both count.
    log(mult > 0 ? 'healed' : ours ? 'damage_taken' : 'damage_dealt',
      { target: c.name, amount: res?.landed ?? Math.abs(n), via: linked ? 'dm' : 'stage' }, who);
    if (res?.downed) log(ours ? 'downed' : 'kill', { name: c.name, target: c.name }, who);
    redraw();
  };
  top.append(amount);
  top.append(dmgType);
  // What this creature actually shrugs off. Without it the picker is a
  // guess: the defences live in the statblock, which is not on this screen.
  const defences = [];
  if (c.resistances?.length) defences.push(`resists ${c.resistances.join(', ')}`);
  if (c.immunities?.length) defences.push(`immune to ${c.immunities.join(', ')}`);
  if (defences.length) {
    top.append(el('span', {
      class: 'muted', style: 'font-size:12px;align-self:center',
    }, defences.join(' · ')));
  }
  top.append(el('button', { class: 'act small', onClick: () => apply(-1) }, 'Hit'));
  top.append(el('button', { class: 'act ghost small', onClick: () => apply(+1) }, 'Heal'));
  top.append(el('button', {
    class: 'act ghost small',
    'aria-label': `Set concentration for ${c.name}`,
    onClick: async () => {
      const what = await sheetPrompt({
        title: 'Concentration',
        label: 'Concentrating on what? (blank to clear)',
        value: c.concentrating || '',
      });
      if (what === null) return;
      if (linked) {
        await changeHero(c, (hero) => ({ ...hero, concentration: what.trim() || null }))
          .catch(notSaved);
      } else setConcentration(c.id, what);
      redraw();
    },
  }, 'conc'));
  top.append(el('button', {
    class: 'act ghost small', onClick: () => {
      remove(c.id);
      // The last one out ends it. An empty round four is nobody's fight.
      if (state.started && !state.combatants.length) endFight().then(redraw);
      redraw();
    },
  }, '×'));
  row.append(top);

  // Conditions: the six a fight actually uses, then the rest behind a toggle.
  const COMMON = ['Prone', 'Grappled', 'Restrained', 'Frightened',
    'Poisoned', 'Stunned'];
  const conds = el('div', { style: 'margin-top:5px;display:flex;gap:4px;flex-wrap:wrap' });
  const names = (CONDITIONS || []).map((x) => (typeof x === 'string' ? x : x.name));
  const list = names.length ? names : COMMON;
  for (const name of list.filter((n) => COMMON.includes(n) || c.conditions.includes(n))) {
    const on = c.conditions.includes(name);
    conds.append(el('button', {
      class: `act ${on ? '' : 'ghost'} small`,
      style: 'font-size:10px;padding:2px 7px',
      onClick: () => {
        if (linked) { setHeroCondition(c.id, name, !on).then(redraw, notSaved); return; }
        toggleCondition(c.id, name); redraw();
      },
    }, name));
  }
  row.append(conds);

  if (c.conditions.length) {
    row.append(el('div', { class: 'muted', style: 'font-size:11px;margin-top:3px' },
      `Conditions: ${esc(c.conditions.join(', '))}`));
  }
  return row;
}
