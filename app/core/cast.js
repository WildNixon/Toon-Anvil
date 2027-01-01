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

async function ask(path, body) {
  const res = await fetch(`${serverBase()}${path}`, { method: body ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json', 'X-Toon-Client': CLIENT_ID, ...authHeaders() }, ...(body ? { body: JSON.stringify(body) } : {}) });
  const said = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(said.error || 'The server did not take it.');
  return said;
}

let reads = 0;
/** What is shown, as this seat may have it. An answer that an older question brought is no news. */
export async function readCast() {
  if (!canCast()) return OFF;
  const mine = reads += 1;
  try {
    const got = await ask('/api/cast');
    if (mine === reads) { now = got.on ? got : { ...OFF, screens: got.screens || 0 }; tell(); }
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
      try { await ask('/api/cast', body); break; } catch (err) {
        if (waits) break;                            // a newer one goes instead
        if (n > 1) throw err;
        await new Promise((ok) => { setTimeout(ok, 400 * (n + 1)); });
      }
    }
    reads += 1;                                      // what was asked before this is no news any more
  }
}
/** Show this. Only the newest goes out when the DM is quicker than the wifi. */
export function put(body) {
  if (!canCast()) return Promise.resolve(false);
  waits = body;
  reads += 1;
  sending ||= send().finally(() => { sending = null; });
  return sending.then(() => true);
}
export const newScreen = () => ask('/api/cast/screen', {});
