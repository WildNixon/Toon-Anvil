/**
 * The packs of worlds (core/realm.js) as they are in hand: read once, and heard of from then on. What writes or works
 * with the world of a campaign asks packOf(), which answers at once. Until they are read it is as if there were none.
 */

import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import { tidyPack } from '../../core/realm.js';
import * as session from '../../core/session.js';
import { repaintDays } from './days.js';

let packs = new Map();
let ready = false;
let hearing = false;
let reading = null;

/** At a table only the DM has any. */
const mayRead = () => !session.isOpen() || session.isDm();

/** Nothing is asked again while it stands. A player's page never asks at all. */
export async function readPacks(again = false) {
  if (!mayRead()) return;
  if (!hearing) {
    hearing = true;
    session.onOwnChange(() => { ready = false; packs = new Map(); });
    live.subscribe(['realms'], () => { readPacks(true); });
  }
  if (ready && !again) return;
  if (reading && !again) { await reading; return; }
  const mine = db.list('realms').then((rows) => {
    if (reading !== mine) return;
    packs = new Map(rows.filter((r) => r?.id && !r._error && !r.answers).map((r) => [r.id, tidyPack(r)]));
    ready = true;
    repaintDays();
  }).catch(() => { /* the last ones stand */ }).finally(() => { if (reading === mine) reading = null; });
  reading = mine;
  await mine;
}

export const allPacks = () => [...packs.values()].sort((a, b) => String(a.name).localeCompare(String(b.name)) || (a.id < b.id ? -1 : 1));
export const keepPack = (pack) => { packs = new Map(packs).set(pack.id, tidyPack(pack)); };
export const dropPack = (id) => { const now = new Map(packs); now.delete(id); packs = now; };
/** The pack this campaign is set in, in use or not, or null. */
export const chosenOf = (campaign) => packs.get(campaign?.realm?.id) || null;
/** The same, when the DM has not turned it off. */
export const packOf = (campaign) => (campaign?.realm?.off === true ? null : chosenOf(campaign));
