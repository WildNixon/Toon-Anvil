/**
 * Who is using this browser.
 *
 * With no table open this module answers "nobody, and it does not matter" -
 * single-player has no login and must not grow one. The moment a DM opens a
 * table, every browser needs a token to write anything, and this is where that
 * token lives.
 *
 * The token is stored in localStorage so a player who reloads mid-session is
 * not asked to rejoin. It is a bearer token for a game at a table, not a
 * credential worth defending: the honest description, which the UI repeats, is
 * that a join code keeps a stranger on the same wifi from wandering in - it is
 * not authentication and this project does not claim it is.
 */

import { TOKEN_KEY, authHeaders, serverBase, db, CLIENT_ID, ownComputer, token } from './db.js';
import * as live from './live.js';
import { refs } from './store.js';

export { authHeaders, token };

let cached = null;

function setToken(value) {
  try {
    if (value) localStorage.setItem(TOKEN_KEY, value);
    else localStorage.removeItem(TOKEN_KEY);
  } catch { /* private mode: the session lasts as long as the tab */ }
}

/**
 * One call to the table API, which NEVER throws on a dead server.
 *
 * It used to let a network failure reject, and every caller awaited it
 * without a catch - so with the server stopped, pressing a button did
 * absolutely nothing: no error, no toast, no change, and any `busy` flag the
 * caller had set stayed set, which quietly bricked every later press too.
 * A screen that says everything is fine is the worst shape a failure takes.
 *
 * A refusal (403, 409) is a fact about who you are and comes back as one.
 * A transport failure is a fact about the SERVER, and comes back saying so.
 */
async function api(path, opts = {}) {
  let res;
  try {
    res = await fetch(`${serverBase()}${path}`, {
      // Who is asking, as db.js does: without it the DM's own "Host a game"
      // came back as somebody else's, before the token it brought was kept,
      // and the join box covered the code.
      headers: { 'Content-Type': 'application/json', 'X-Toon-Client': CLIENT_ID, ...authHeaders() },
      ...opts,
    });
  } catch {
    return {
      status: 0,
      offline: true,
      error: ownComputer()
        ? 'The server is not answering. It may have stopped - restart it with "python run.py".'
        : 'The game is not answering. Check the wifi, or ask the DM.',
    };
  }
  const data = await res.json().catch(() => ({}));
  return { status: res.status, ...data };
}

/* ------------------------------------------------------------------ */

const ASK_AGAIN_MS = 1000;
const ASK_AGAIN_MAX_MS = 10000;
let askTimer = null;
let asks = 0;

/** Only somebody with a server to share has a table to ask about. */
function sharing() {
  try { return db.mode === 'server'; } catch { return false; }
}

/**
 * Ask soon, because nobody else will: the news that made us ask has already
 * been heard. When an answer comes, the screens are told to look.
 */
function askAgain() {
  if (askTimer || !sharing()) return;
  const wait = Math.min(ASK_AGAIN_MS * 2 ** asks, ASK_AGAIN_MAX_MS);
  asks += 1;
  askTimer = setTimeout(async () => {
    askTimer = null;
    await refresh();
    if (!askTimer) live.wake('table');
  }, wait);
}

/**
 * The current table and my place at it.
 *
 * Never throws: with no server, or an old build, the answer is simply "no
 * table", which is the same state solo play is already in.
 *
 * Silence is not that answer. One lost request used to read as "the table was
 * closed" and drop the DM out of a running fight. So a server that did not
 * answer leaves the last table standing, and is asked again.
 */
export async function refresh() {
  const now = await api('/api/table');
  const silent = now.offline || now.status >= 500
    || (now.status === 200 && typeof now.open !== 'boolean' && !now.waiting);
  if (!silent) {
    cached = now.waiting ? { me: null, profiles: [], ...now, open: false } : now;
    clearTimeout(askTimer);
    askTimer = null;
    asks = 0;
  } else {
    if (!cached) cached = { ...now, open: false, me: null, profiles: [] };
    askAgain();
  }
  return cached;
}

export function current() { return cached; }
export function isOpen() { return Boolean(cached?.open); }
export function me() { return cached?.me || null; }

/** No table yet, and this is not the DM's computer: nothing to do but wait. */
export function waiting() { return Boolean(cached?.waiting) && !isOpen(); }

/**
 * Told after this browser itself changed its place at the table. The live feed
 * leaves out our own changes, so the shell hears of them here: once the token
 * is kept and the table read again, never before.
 */
const ownWatchers = new Set();
export function onOwnChange(fn) {
  ownWatchers.add(fn);
  return () => ownWatchers.delete(fn);
}
async function settled() {
  await refresh();
  for (const fn of ownWatchers) {
    // eslint-disable-next-line no-await-in-loop
    try { await fn(); } catch (err) { console.error('[session] own change', err); }
  }
}

/* ------------------------------------------------------------------ */
/* the seat: player or Dungeon Master                                  */
/* ------------------------------------------------------------------ */

const ROLE_KEY = 'toonanvil.role';

// A sandbox seat lives here and only here - trying the DM screen in a
// sandbox must not change what the real session shows tomorrow.
let roleMemory = null;

/** The sandbox's seat rule, or null when this is not a sandbox. */
function ephemeralSeat() {
  const p = new URLSearchParams(globalThis.location?.search || '');
  if (p.get('storage') !== 'memory') return null;
  // Default HERO seat: the sandbox opens as the player app, and the seat
  // plaque is one click from the DM shell. (It used to default to DM, but
  // under pure shells that would boot a sandbox with no Build - and both
  // the person and the test harness reach for Build first.)
  // ?seat=dm boots the DM shell; ?seat=ask shows the first-run welcome.
  return p.get('seat') || 'player';
}

/** The seat chosen on THIS device, before any table has a say. */
export function localRole() {
  const eph = ephemeralSeat();
  if (eph === 'dm' || eph === 'player') return roleMemory ?? eph;
  if (eph === 'ask') return roleMemory;
  try { return localStorage.getItem(ROLE_KEY); } catch { return null; }
}

export function setLocalRole(role) {
  if (ephemeralSeat()) { roleMemory = role; return; }
  try {
    if (role) localStorage.setItem(ROLE_KEY, role);
    else localStorage.removeItem(ROLE_KEY);
  } catch { /* private mode: the seat lasts as long as the tab */ }
}

/**
 * Who is the DM, as one pure rule.
 *
 * The table's seat always wins: joining somebody's game as a player makes you
 * a player there no matter what this device remembers. With no table, the
 * remembered local seat decides. This chooses which SCREENS exist - it is
 * navigation, not security. The server refuses a player's writes regardless
 * of what any browser believes about itself.
 */
export function resolveSeat({ tableOpen, tableRole, localRole: local }) {
  if (tableOpen) return tableRole === 'dm' ? 'dm' : 'player';
  return local === 'dm' ? 'dm' : 'player';
}

export function isDm() {
  if (waiting()) return false;   // the DM's seat is at the DM's computer
  return resolveSeat({
    tableOpen: isOpen(),
    tableRole: cached?.me?.role || null,
    localRole: localRole(),
  }) === 'dm';
}

/** No table, no chosen seat: the first-run welcome should ask. */
refs.seat = () => (isDm() ? 'dm' : isOpen() ? 'player' : 'alone');

export function needsSeat() { return !isOpen() && !waiting() && !localRole(); }

/* ------------------------------------------------------------------ */
/* the forge and the grants                                            */
/* ------------------------------------------------------------------ */

/** Is character building open? Meaningless (false) with no table. */
export function forgeOpen() { return Boolean(cached?.forgeOpen); }

/** Grants visible to THIS browser - the server already scoped them. */
export function grants() { return cached?.grants || {}; }

/** The level this character may reach, or null. */
export function myGrant(characterId) {
  const g = grants()[characterId];
  return g === undefined ? null : g;
}

/** Does any character this profile owns hold a grant? Drives the nav. */
export function hasAnyGrant() {
  const ids = cached?.me?.characterIds || [];
  return ids.some((id) => id in grants());
}

/** DM only - the server refuses anyone else. */
export async function setForge(open) {
  const out = await api('/api/table/forge', {
    method: 'POST', body: JSON.stringify({ open }),
  });
  await refresh();
  return out;
}

/** How heroes trade at this table: 'approve', 'free' or 'off'. Alone, nobody is asked. */
export const trading = () => (isOpen() ? cached?.trading || 'approve' : 'free');

/** DM only. */
export async function setTrading(how) {
  const out = await api('/api/table/trading', { method: 'POST', body: JSON.stringify({ how }) });
  await refresh();
  return out;
}

/** DM only: may players lay effects on each other's heroes? */
export async function setGiving(open) {
  const out = await api('/api/table/giving', { method: 'POST', body: JSON.stringify({ open }) });
  await refresh();
  return out;
}
export const givingOpen = () => cached?.giving !== false;

/** DM only: may players send each other words that only the two of them read? */
export async function setWords(open) {
  const out = await api('/api/table/words', { method: 'POST', body: JSON.stringify({ open }) });
  await refresh();
  return out;
}
export const wordsOpen = () => cached?.words !== false;

/** DM only. characterId 'party' grants every player's character at once. */
export async function grant({ characterId, toLevel = null, revoke = false }) {
  const out = await api('/api/table/grant', {
    method: 'POST', body: JSON.stringify({ characterId, toLevel, revoke }),
  });
  await refresh();
  return out;
}

/**
 * Which modes exist for whom - one pure rule, testable as a table.
 *
 * Two shells. The seat picks one, whole: the DM's app is the captain's
 * screens (Stage, Screen, Deck, Prep, World, World book, Story, Setup) and nothing else; the player's
 * app is about what they control - Build only while the forge is open or a
 * grant is waiting, the solo Combat tracker never while a table runs the
 * real fight. Settings' gear serves both. The seat plaque in the top bar is
 * the switch (solo) and the lock (at a table).
 *
 * Navigation, not security: the server refuses what it refuses regardless.
 */
export function navFor({ tableOpen, seat, forgeOpen: forge, hasGrant }, modes) {
  const shell = seat === 'dm' ? 'dm' : 'player';
  return modes.filter((m) => {
    if (m.gear) return true;                       // Settings serves both shells
    // The lobby is the one screen both seats share: hosting and joining are
    // the same room from two sides, and hiding it from the DM shell would
    // mean the person running the game cannot see who has turned up.
    if (m.always) return true;
    // THE hard split: a mode belongs to one shell, and the seat picks the
    // shell. The DM's app is the same solo and at a table - that is the
    // whole point of it being an app rather than a tab.
    if ((m.shell || 'player') !== shell) return false;
    if (m.tableOnly && !tableOpen) return false;
    if (m.soloOnly && tableOpen) return false;
    if (m.id === 'build' && tableOpen && !forge && !hasGrant) return false;
    return true;
  });
}

/** Joined, or looking at a table we have not been let into yet. */
export function needsJoin() { return isOpen() && !cached?.me; }

/** Characters this browser may edit. DM: all of them. */
export function ownedCharacterIds() {
  if (!isOpen() || isDm()) return null;          // null means "no restriction"
  return new Set(cached?.me?.characterIds || []);
}

export function mayEdit(character) {
  const owned = ownedCharacterIds();
  if (owned === null) return true;
  return owned.has(character?.id) || character?.ownerId === cached?.me?.id;
}

/**
 * The seat colour behind a character, or null. One lookup for every
 * surface that tints by owner - rail rows, runner rows, party vitals,
 * roll cards - so they cannot drift apart on what "whose" means.
 */
export function colourOf(characterId) {
  if (!characterId) return null;
  for (const p of cached?.profiles || []) {
    if ((p.characterIds || []).includes(characterId)) return p.colour || null;
  }
  return null;
}

/**
 * The fight the table shares, or null when there is none. Throws when it cannot
 * be read: a caller that is told null will say there is none.
 */
export async function sharedFight() {
  return isOpen() ? await db.get('encounters', 'current') || null : null;
}

/* ------------------------------------------------------------------ */

export async function openTable(name = 'DM', { campaignId = null, campaignName = null } = {}) {
  // The campaign is optional: naming one stamps it on the table so every
  // seat's queue can say what the room is playing; naming none is a pickup
  // game, which is a way to play and not a mistake.
  const out = await api('/api/table/open', {
    method: 'POST', body: JSON.stringify({ name, campaignId, campaignName }),
  });
  if (out.token) setToken(out.token);
  await settled();
  return out;
}

/**
 * Begin the session, or send everyone back to the lobby.
 *
 * Separate from opening: a table can be open for ten minutes while people
 * pick characters. Starting is the moment the DM says go, and every seat is
 * watching this one flag so five phones leave the queue together instead of
 * being told to navigate one at a time.
 */
export async function setStarted(started = true) {
  const out = await api('/api/table/start', {
    method: 'POST', body: JSON.stringify({ started }),
  });
  await settled();
  return out;
}

export function started() { return Boolean(cached?.started); }

/** The DM says "one moment": every seat reads it, and the fight, the turn and what runs out stay as they are. */
export async function setPaused(paused = true) {
  const out = await api('/api/table/pause', { method: 'POST', body: JSON.stringify({ paused }) });
  await settled();
  return out;
}
/** The fight that was on when the table last closed: { name, round, foes }, or null. Only the DM reads it. */
export const heldFight = () => (isOpen() && cached?.heldFight) || null;
/** Go on with it, or let it go. */
export async function takeHeld(bring) {
  const out = await api('/api/table/held', { method: 'POST', body: JSON.stringify({ do: bring ? 'bring' : 'forget' }) });
  await settled();
  return out;
}
export const paused = () => isOpen() && Boolean(cached?.paused);

export async function closeTable() {
  // A fight that is on waits for the next session, and only the DM is told of it.
  const out = await api('/api/table/close', { method: 'POST', body: JSON.stringify({ hold: true }) });
  if (!out.ok) return out;      // still open, and still theirs to close
  setToken(null);
  await settled();
  return out;
}

export async function join({ code, name, profileId = null }) {
  const out = await api('/api/table/join', {
    method: 'POST', body: JSON.stringify({ code, name, profileId }),
  });
  if (out.ok && out.token) setToken(out.token);
  await settled();
  return out;
}

export async function leave() {
  const out = await api('/api/table/leave', { method: 'POST' });
  // Not heard: the seat, and the hero in it, are still taken in this name.
  if (out.offline) return out;
  setToken(null);
  await settled();
  return out;
}

/** This browser runs on the computer of the game, and its seat is not the DM's: the server sends the code to nobody else. */
export const atDesk = () => isOpen() && Boolean(cached?.code) && cached?.me?.role !== 'dm';
/** The DM's seat again, for a browser that lost it. Every other seat stays. */
export async function reseat() {
  const out = await api('/api/table/reseat', { method: 'POST' });
  if (out.ok && out.token) setToken(out.token);
  await settled();
  return out;
}
/** DM only: the seat of a player who is not there any more. Their hero is free, and kept. */
export async function freeSeat(profileId) {
  const out = await api('/api/table/free', { method: 'POST', body: JSON.stringify({ profileId }) });
  await settled();
  return out;
}
/** "That is my hero": asks the DM for one that another phone holds. Null takes it back. */
export async function askFor(characterId) {
  const out = await api('/api/table/ask', { method: 'POST', body: JSON.stringify({ characterId }) });
  await settled();
  return out;
}
/** The hero this seat waits for, or null. */
export const askedFor = () => cached?.asked || null;
/** DM only: [{ seat, hero }], the players who ask for a hero that another one holds. */
export const heroAsks = () => cached?.asks || [];
export async function answerAsk({ seat, hero }, yes) {
  const out = await api('/api/table/answer', { method: 'POST', body: JSON.stringify({ profileId: seat, characterId: hero, yes }) });
  await settled();
  return out;
}

/** The heroes this page is asking for itself: nobody has to be told of those (ui/cards-live.js). */
export const tookMyself = new Set();

/** Bind a character to a profile - mine, or anyone's if I am the DM. */
export async function claim(characterId, profileId = null) {
  if (!profileId) tookMyself.add(characterId);
  const out = await api('/api/table/claim', {
    method: 'POST', body: JSON.stringify({ characterId, profileId }),
  });
  await settled();
  tookMyself.delete(characterId);
  return out;
}

/**
 * The heroes the DM's counts are about: while a table is open those of the seats and those
 * in the fight (`inFight`, their ids), else all on this computer. `left` are the
 * others, who could still be brought into a fight: the page names them.
 */
export function heroesHere(heroes, inFight = []) {
  if (!isOpen()) return { heroes, table: false, left: [] };
  const here = new Set([...(current()?.profiles || []).flatMap((p) => p.characterIds || []), ...inFight]);
  return { heroes: heroes.filter((h) => here.has(h.id)), table: true, left: heroes.filter((h) => !here.has(h.id)) };
}
