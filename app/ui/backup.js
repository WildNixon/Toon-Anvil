/**
 * Saving a backup, from Settings and from the Lobby after an evening; and the second
 * file, with what is no text: recordings and the fights that wait (tools/recordings.py).
 */
import { inWords, toast } from '../core/store.js';
import { db, serverBase } from '../core/db.js';
import * as session from '../core/session.js';
import { saveRecord } from '../core/export.js';
import { calledIn, countOf, makeBackup, oddHeroes, privateLines } from '../core/transfer.js';
import { backupSaved } from '../core/backup-due.js';
import { VERSION } from '../version.js';

/** "2 heroes, 1 campaign and 340 Story entries" */
export function tally(rows, events = 0) {
  const n = {};
  for (const [kind] of rows) n[kind] = (n[kind] || 0) + 1;
  const parts = Object.entries(n).map(([kind, k]) => countOf(kind, k));
  if (events) parts.push(countOf('events', events));
  return inWords(parts) || 'nothing';
}

/** Save it. Gives what is odd in it, in sentences. Throws with `missing` when a record cannot be read, and `without` leaves those out. */
export async function saveBackup(prefix = 'toon-anvil-backup', { without = false } = {}) {
  const data = await makeBackup(db, VERSION, { without });
  saveRecord('json', { title: 'Backup', name: `${prefix}-${data.exportedAt.slice(0, 10)}`, data: () => data });
  const rows = Object.entries(data.records).flatMap(([kind, r]) => r.map(() => [kind]));
  const kept = privateLines(data.events);
  toast(`Saved ${tally(rows, data.events.length)}.${kept
    ? ` ${kept} of them ${kept === 1 ? 'is a line' : 'are lines'} only the writer reads in the app.` : ''}${data.missing
    ? ` Not in it: ${inWords(data.missing.map(calledIn))}.` : ''}`, data.missing ? 'warn' : 'ok');
  backupSaved(data.exportedAt);
  return oddHeroes(data.records.characters);
}

async function ask(path, options = {}) {
  const res = await fetch(`${serverBase()}${path}`, { ...options, headers: { ...session.authHeaders(), ...options.headers } });
  if (res.ok) return res;
  throw new Error((await res.json().catch(() => ({}))).error || 'The server did not answer. Try again.');
}

/** { recordings, fights, bytes } */
export const recordingsHere = async () => (await ask('/api/recordings')).json();
export async function saveRecordings() {
  const res = await ask('/api/recordings/file');
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement('a'), { href: url, download: `toon-anvil-recordings-${new Date().toISOString().slice(0, 10)}.zip` });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  const bad = Number(res.headers.get('X-Left-Out')) || 0;
  if (bad) toast(`${bad === 1 ? 'One file is' : `${bad} files are`} damaged on this computer and not in it. The others are.`, 'warn');
}
export const bringRecordings = async (file) => (await ask('/api/recordings', { method: 'POST', body: file, headers: { 'Content-Type': 'application/zip' } })).json();
