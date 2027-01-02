/**
 * What the DM shows now on the big screen and on the phones: one living map at a
 * time. The server keeps it and says who gets what (tools/castboard.py). A player's
 * page gets the picture and nothing else, and only while the DM shows it on phones.
 *
 * With no server there is nobody to show it to: put() says so and keeps nothing.
 */

import { CLIENT_ID, authHeaders, db, serverBase } from './db.js';
import * as live from './live.js';

const OFF = { on: false };
let now = OFF;
const hearers = new Set();
const tell = () => { for (const fn of [...hearers]) fn(now); };

export const castNow = () => now;
export function onCast(fn) { hearers.add(fn); return () => hearers.delete(fn); }
export const canCast = () => { try { return db.mode === 'server'; } catch { return false; } };

const PATIENCE = 8000;
/** A question that hangs on a bad wifi must not hold back the next one. An error has the `status` the server gave, or 0. */
async function ask(path, body) {
  const stop = new AbortController();
  const clock = setTimeout(() => stop.abort(), PATIENCE);
  try {
    const res = await fetch(`${serverBase()}${path}`, { signal: stop.signal, method: body ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json', 'X-Toon-Client': CLIENT_ID, ...authHeaders() }, ...(body ? { body: JSON.stringify(body) } : {}) });
    const said = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error(said.error || 'The server did not take it.'), { status: res.status, newer: said.newer === true });
    if (body && said.rev !== undefined) rev = said.rev;
    return said;
  } catch (err) {
    throw err.status ? err : Object.assign(new Error(stop.signal.aborted ? 'the server does not answer' : err.message || String(err)), { status: 0 });
  } finally { clearTimeout(clock); }
}
/** A refusal stays one, however often it is asked. Only what did not arrive, or broke, goes again. */
export const goesAgain = (err) => !err?.status || err.status >= 500;

let rev = null;             // the newest this page knows of: what it sends is a change of that one
/** Did this page send what is shown? Another device of the DM's may have. */
export const isMine = (x = now) => !x.by || x.by === CLIENT_ID;

let reads = 0;
let askAfter = false;
let reading = null;         // the newest question
/**
 * What is shown, as this seat may have it. An answer that an older question brought is no news:
 * whoever asked that one waits for the newer, or they would go by what is not known here yet.
 */
export function readCast() {
  const mine = askNow().then((got) => (reading === mine ? got : reading));
  reading = mine;
  return mine;
}
async function askNow() {
  if (!canCast()) return OFF;
  // While something goes out, an answer may be older than it. So it is asked when that is done.
  if (sending) { askAfter = true; return now; }
  const mine = reads += 1;
  try {
    const got = await ask('/api/cast');
    if (mine === reads) { rev = got.rev ?? rev; now = got.on ? got : { ...OFF, screens: got.screens || 0 }; tell(); }
  } catch { /* it is asked again with the next news */ }
  return now;
}

let listening = false;
export function listen() {
  if (listening || !canCast()) return;
  listening = true;
  live.subscribe(['cast', 'table'], () => readCast());
  readCast();
}

/* ---- the DM's side ---- */

let waits = null;            // the newest that is not sent yet
let sending = null;
async function send() {
  while (waits) {
    const body = waits;
    waits = null;
    for (let n = 0; ; n += 1) {
      try { await ask('/api/cast', { ...body, base: rev }); break; } catch (err) {
        if (waits) break;                            // a newer one goes instead
        if (n > 1 || !goesAgain(err)) throw err;
        await new Promise((ok) => { setTimeout(ok, 400 * (n + 1)); });
      }
    }
  }
}
/** Show this. Only the newest goes out when the DM is quicker than the wifi. */
export function put(body) {
  if (!canCast()) return Promise.resolve(false);
  waits = body;
  reads += 1;
  sending ||= send().finally(() => { sending = null; if (askAfter) { askAfter = false; readCast(); } });
  return sending.then(() => true);
}
export const newScreen = () => ask('/api/cast/screen', {});
