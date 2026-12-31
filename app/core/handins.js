/** Characters handed in as a PDF: what the server keeps of them (tools/handin.py). */

import { authHeaders, serverBase } from './db.js';
import * as live from './live.js';

export const NOTE_PARTS = [['all', 'For all of it'], ['class', 'Class'], ['background', 'Background'], ['species', 'Species'],
  ['scores', 'Ability scores'], ['skills', 'Skills'], ['spells', 'Spells'], ['gear', 'Gear']];

let rows = [];
/** As last read. */
export const handins = () => rows;

async function ask(path, opts = {}) {
  let res;
  try { res = await fetch(`${serverBase()}${path}`, { ...opts, headers: { ...authHeaders(), ...(opts.headers || {}) } }); }
  catch { return { status: 0, error: 'The game is not answering. Try again in a moment.' }; }
  const said = await res.json().catch(() => ({}));
  return Array.isArray(said) ? { status: res.status, rows: said } : { status: res.status, ...said };
}

/** Read them again: a player has their own, the DM has those that were handed in. */
export async function readHandins() {
  const out = await ask('/api/handins');
  if (out.rows) rows = out.rows;
  else if (out.status === 401) rows = [];
  return rows;
}

/** What stands in this PDF: { id, boxes, text, pages } or { error }. */
export const sendPdf = (file) => ask('/api/handin/pdf', { method: 'POST', body: file,
  headers: { 'Content-Type': 'application/pdf', 'X-Filename': encodeURIComponent(file.name) } });

/** One step of one of them, and the list is read again. */
export async function handin(what) {
  const out = await ask('/api/handin', { method: 'POST', body: JSON.stringify(what), headers: { 'Content-Type': 'application/json' } });
  await readHandins();
  live.wake('handins');
  return out;
}

export async function pdfOf(id) {
  const res = await fetch(`${serverBase()}/api/handins/${encodeURIComponent(id)}/pdf`, { headers: authHeaders() });
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.error || 'That PDF could not be read.');
  return new Blob([await res.arrayBuffer()], { type: 'application/pdf' });
}
