/**
 * Live state: knowing when somebody else changed something.
 *
 * The server keeps a revision counter and a short list of what changed. This
 * module watches it two ways and prefers the fast one:
 *
 *   stream   an EventSource held open. Changes arrive in milliseconds.
 *   poll     GET /api/changes?since=N on a timer. Slower, and the one that
 *            always works - through proxies, after a sleep, when the stream
 *            budget is full.
 *
 * The stream is the optimisation; polling is the guarantee. Any failure falls
 * back rather than surfacing, because a DM mid-combat should never have to
 * think about transport.
 *
 * What arrives is only WHAT changed, never the record. Subscribers re-fetch
 * what they display, so there is exactly one source of truth and no chance of
 * a pushed copy disagreeing with the stored one.
 */

import { authHeaders, serverBase, db, CLIENT_ID } from './db.js';

const POLL_MS = 2000;
// After this many silent polls, stop asking so hard. A tab left open
// overnight should not hammer a laptop.
const IDLE_AFTER = 150;
const IDLE_POLL_MS = 15000;

let rev = 0;
// Which run of the server `rev` was counted in. A restart starts the count
// again, and a phone that slept through one may wake to a number that looks
// perfectly ordinary.
let run = null;
let source = null;
let timer = null;
let idleTicks = 0;
let mode = 'off';
let started = false;

const subscribers = new Set();

/**
 * Watch for changes.
 *
 * `kinds` is a list like ['characters', 'table'] or null for everything.
 * Returns an unsubscribe function.
 */
export function subscribe(kinds, fn) {
  const entry = { kinds: kinds ? new Set(kinds) : null, fn };
  subscribers.add(entry);
  return () => subscribers.delete(entry);
}

const HEARD_MOST = 50;
const heard = [];             // the last deliveries: { n, changes, gap }
let deliveries = 0;

/**
 * For a screen that reads first and listens when it is drawn: asked before the
 * first read, its `subscribe` also brings what was told between the two. It
 * came too late for that read, and too early for that ear, and nobody says it
 * twice: the shelf of a shop, a name on the list, stayed old until the next news.
 */
export function fromHere() {
  const from = deliveries;
  return { subscribe(kinds, fn) {
    const stop = subscribe(kinds, fn);
    const missed = heard.filter((h) => h.n > from);
    const gap = deliveries - from > missed.length || missed.some((h) => h.gap);
    const changes = missed.flatMap((h) => h.changes).filter((c) => !kinds || kinds.includes(c.kind));
    let on = true;
    if (gap || changes.length) queueMicrotask(() => { if (on) fn({ changes, gap, rev }); });
    return () => { on = false; return stop(); };
  } };
}

/**
 * Has the server stopped answering?
 *
 * The poll already knew - it caught the failure and returned false - but it
 * told nobody, so the app went on looking perfectly healthy with every
 * button quietly doing nothing. That is the worst shape a failure can take:
 * a screen that says everything is fine.
 *
 * Counted rather than tripped on the first miss, because one dropped request
 * on a busy laptop is not a stopped server.
 */
const REACH_MISSES_BEFORE_GONE = 2;
let misses = 0;
let reachable = true;
const reachWatchers = new Set();

export function serverReachable() { return reachable; }

/** Called with (reachable) whenever that answer changes. Returns unsubscribe. */
export function onReachChange(fn) {
  reachWatchers.add(fn);
  return () => reachWatchers.delete(fn);
}

/**
 * A heartbeat that measures reachability directly, whatever transport is up.
 *
 * The first version inferred it from the poll, which meant it only worked in
 * poll mode: with a stream open, a killed server left EventSource retrying
 * in CONNECTING forever, the poll never ran, and the app cheerfully reported
 * `reachable: true` while every button failed. Inferring a fact from a side
 * effect of an unrelated mechanism is how you get an answer that is right
 * most of the time and silent exactly when it matters.
 *
 * So this asks. One tiny request every REACH_MS, independent of stream or
 * poll - cheap next to the 2s change poll it sits beside, and it cannot be
 * defeated by a transport quirk.
 */
const REACH_MS = 10000;
let reachTimer = null;

async function reachPing() {
  try {
    const res = await fetch(`${serverBase()}/api/health`, { cache: 'no-store' });
    noteReach(res.ok);
  } catch {
    noteReach(false);
  }
}

function startReachWatch() {
  if (reachTimer) return;
  // The server has just answered mark(), so it is there.
  if (!marked) reachPing();
  reachTimer = setInterval(reachPing, REACH_MS);
}

function noteReach(ok) {
  misses = ok ? 0 : misses + 1;
  const now = ok || misses < REACH_MISSES_BEFORE_GONE;
  if (now === reachable) return;
  reachable = now;
  for (const fn of reachWatchers) {
    try { fn(reachable); } catch { /* a bad watcher must not stop the rest */ }
  }
}

export function status() {
  return { mode, rev, subscribers: subscribers.size, reachable };
}

/**
 * Is this delivery only the event log growing - a roll, a line in the story?
 * It changes no record, so a screen updates its feeds (refreshFeeds) and
 * leaves the rest of itself alone.
 */
export function onlyEvents({ changes, gap } = {}) {
  // A check the DM asks for (`events`/`check`) is no line of a feed: a screen
  // reads again, so that the phone it is for shows it.
  return !gap && Boolean(changes?.length) && changes.every((c) => c.kind === 'events' && c.id !== 'check');
}

function deliver(changes, gap) {
  db.asked?.clear();      // what is on its way was asked for before this
  // A gap means we were away longer than the server remembers, so we cannot
  // say what changed - only that something did. Subscribers are told, and the
  // honest response is a full re-read rather than a partial update.
  heard.push({ n: deliveries += 1, changes, gap });
  if (heard.length > HEARD_MOST) heard.shift();
  for (const { kinds, fn } of subscribers) {
    const mine = gap ? changes
      : changes.filter((c) => !kinds || kinds.has(c.kind));
    if (gap || mine.length) {
      try { fn({ changes: mine, gap, rev }); } catch { /* a bad subscriber
        must not stop the others from being told */ }
    }
  }
}

/**
 * Take one answer from the server - a poll's body or a stream message - and
 * tell the subscribers what it means.
 *
 * Exported so the gym can grade the three rules here without a server: an
 * echo of this tab's own write is dropped, a revision that went backwards
 * is a gap, and a gap reaches every subscriber whatever kinds it asked for.
 */
export function apply(payload) {
  if (!payload) return;
  const restarted = Boolean(run && payload.run && payload.run !== run);
  if (payload.run) run = payload.run;
  if (typeof payload.rev === 'number') {
    // A rev that went BACKWARDS means the server restarted and its counter
    // reset. Treat it as a gap: everything we believe may be stale.
    if (payload.rev < rev || restarted) {
      rev = payload.rev;
      deliver([], true);
      return;
    }
    rev = payload.rev;
  }
  // Drop the echo of our own writes. The server tags each change with the tab
  // that caused it, and re-rendering on your own keystrokes is how a cursor
  // ends up jumping mid-word in Build.
  const changes = (payload.changes || []).filter((c) => c.by !== CLIENT_ID);
  if (changes.length || payload.gap) {
    idleTicks = 0;
    deliver(changes, Boolean(payload.gap));
  }
}

/* ------------------------------------------------------------------ */
/* polling - the one that always works                                 */
/* ------------------------------------------------------------------ */

/** Where we are, as the server counts it, and who asks: it names the writer of
 * a change only to the tab that made it. */
const place = () => `since=${rev}${run ? `&run=${run}` : ''}&client=${CLIENT_ID}`;

async function pollOnce() {
  try {
    // With the seat, which the stream cannot send: what only the DM may hear
    // of, a prep sheet, comes this way.
    const res = await fetch(`${serverBase()}/api/changes?${place()}`, { headers: authHeaders() });
    if (!res.ok) return false;
    apply(await res.json());
    return true;
  } catch {
    return false;
  }
}

function startPolling() {
  mode = 'poll';
  stopPolling();
  const mine = turn;
  const tick = async () => {
    const ok = await pollOnce();
    if (mine !== turn) return;        // a stream opened while this one was asking
    noteReach(ok);
    idleTicks = ok ? idleTicks + 1 : 0;
    const wait = idleTicks > IDLE_AFTER ? IDLE_POLL_MS : POLL_MS;
    timer = setTimeout(tick, wait);
  };
  timer = setTimeout(tick, POLL_MS);
}

let turn = 0;       // one polling loop at a time: an older one sees this and ends

function stopPolling() {
  turn += 1;
  if (timer) { clearTimeout(timer); timer = null; }
}

/* ------------------------------------------------------------------ */
/* stream - the fast path                                              */
/* ------------------------------------------------------------------ */

/**
 * Close this stream and open another in a moment.
 *
 * EventSource would do it by itself, with the address it was made with: the
 * count as it was when the page loaded. Late in the evening that is further
 * back than the server remembers, so every reconnect, about one in four
 * minutes on every phone, read everything again. A new one asks from here.
 */
function restream(wait) {
  source?.close();
  source = null;
  clearTimeout(again);
  again = setTimeout(() => { if (started && !source) startStream(); }, wait);
}
let again = null;

function startStream() {
  if (typeof EventSource === 'undefined') { startPolling(); return; }
  // Whatever polling is running goes on until the stream is open: a stream
  // that is never answered must not leave the screen with neither.
  let mine;
  try {
    mine = new EventSource(`${serverBase()}/api/stream?${place()}`);
  } catch {
    startPolling();
    return;
  }
  source = mine;

  source.onopen = () => {
    mode = 'stream';
    // Belt and braces: keep a slow poll running underneath. A stream can go
    // quiet without erroring - a sleeping laptop, a proxy holding the
    // connection open - and a table that silently stops updating is worse
    // than one that updates slowly.
    stopPolling();
    const slow = turn;
    timer = setTimeout(async function slowTick() {
      await pollOnce();
      if (slow !== turn) return;
      timer = setTimeout(slowTick, IDLE_POLL_MS);
    }, IDLE_POLL_MS);
  };

  source.onmessage = (ev) => {
    let said = null;
    try { said = JSON.parse(ev.data); } catch { return; /* a partial */ }
    apply(said);
    // The server ends a stream every few minutes, and says so first.
    if (said?.type === 'bye' && source === mine) restream(0);
  };

  source.onerror = () => {
    if (source !== mine) return;
    // Polling starts on ANY stream error, not only on CLOSED. When the
    // server stops, EventSource sits in CONNECTING and retries forever - it
    // never reaches CLOSED - so gating the fallback on CLOSED meant nothing
    // ever noticed the server had gone. Measured: with the server killed the
    // app reported mode 'stream', reachable true, and showed no warning at
    // all while every button quietly failed.
    //
    // The poll is the only thing that MEASURES reachability, and its own
    // two-miss counter is what keeps a routine stream restart from being
    // reported as an outage.
    if (mode !== 'poll') startPolling();
    // Try the fast path again shortly; a dropped stream is usually
    // transient and polling is the fallback, not the destination.
    restream(5000);
  };
}

/* ------------------------------------------------------------------ */

let marked = false;
let lost = false;     // it was asked for, and no answer came

/**
 * Note where the server's count stands. Called before the first record is
 * read, so a change that lands between that read and the feed is still news.
 */
export async function mark() {
  lost = true;
  const res = await fetch(`${serverBase()}/api/changes?since=0`);
  // Said, so that whoever asked can ask again.
  if (!res.ok) throw Object.assign(new Error('the change feed did not answer'), { status: res.status });
  const now = await res.json();
  rev = now.rev || 0;
  run = now.run || null;
  marked = true;
  lost = false;
}

/** Begin watching. Safe to call more than once. `shared` is for the gym. */
export async function start({ shared = null } = {}) {
  if (started) return status();
  // Only a shared server can be changed by somebody else. On IndexedDB or in
  // an ephemeral sandbox this browser is the only writer, so watching would
  // burn a connection to be told about our own writes.
  try {
    if (!(shared ?? db.mode === 'server')) { mode = 'off'; return status(); }
  } catch { mode = 'off'; return status(); }

  // Independent of stream or poll, because it is the ONLY thing that
  // actually measures whether the server is there.
  startReachWatch();

  started = true;
  // Learn the current revision first, so the first message is not a flood of
  // everything that happened before this browser existed. But when it was asked
  // for before the first record was read, and lost, those records are older than
  // any count learned now. What changed since would be told to nobody: so then
  // everything is told once.
  try {
    const late = lost;
    if (!marked) await mark();
    if (late) rev = 0;
  } catch {
    // No server: this is a local-storage session and nothing else will ever
    // change the data. Staying 'off' is correct, not a failure.
    started = false;
    mode = 'off';
    return status();
  }
  startPolling();            // until the stream is open, which ends it
  startStream();
  return status();
}

export function stop() {
  started = false;
  marked = false;
  lost = false;
  mode = 'off';
  stopPolling();
  clearTimeout(again);
  if (source) { source.close(); source = null; }
  clearInterval(reachTimer);
  reachTimer = null;
}

/** Tell the screens to read `kind` again, when a read of it had failed. */
export function wake(kind) {
  deliver([{ rev, kind, id: null, by: null }], false);
}

/** Tell the screens to read these of `kind` again: another part of this page has saved them. */
export function wakeFor(kind, ids) {
  deliver(ids.map((id) => ({ rev, kind, id, by: null })), false);
}
