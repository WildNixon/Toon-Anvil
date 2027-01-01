/**
 * What was recorded for the campaign that is open (tools/studio.py): its boxes
 * read aloud, the lines of its people and the sounds of its scenes. Read once
 * for a campaign and then kept; lines.js and studio-scene.js draw it.
 */

import { repaint } from '../../core/store.js';
import { authHeaders, serverBase } from '../../core/db.js';

let at = '';                // the campaign it is of
let made = {};
const tell = () => { repaint('data-lines'); repaint('data-studio-scene'); };

const urlOf = (campaign, id = '') => `/api/studio/${encodeURIComponent(campaign)}${id && `/${id}.mp3`}`;

/** { made, plan } as the server has it. It throws when nobody answers. */
export async function readMade(campaign) {
  const res = await fetch(`${serverBase()}${urlOf(campaign)}`, { headers: authHeaders() });
  const said = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(said.error || `The server said ${res.status}.`);
  madeAre(campaign, said.made);
  return { made: said.made || {}, plan: said.plan || {} };
}
/** After something was made, or read: `now` is the new list of that campaign. */
export function madeAre(campaign, now) {
  if (campaign !== at) return;
  made = now || {};
  tell();
}
/** This campaign is open now. Its recordings are read the first time. */
export function openMade(campaign) {
  if (!campaign || campaign === at) return;
  at = campaign;
  made = {};
  readMade(campaign).catch(() => { if (at === campaign) at = ''; });       // asked again the next time it is drawn
}

/** A recording as playLine() in lines.js takes it. */
export const asPlayed = (campaign, id, row) => ({ id, ...row, url: urlOf(campaign, id) });
const rows = (fit) => Object.entries(made).filter(([, r]) => fit(r)).map(([id, r]) => asPlayed(at, id, r));
export const linesOfPerson = (person) => rows((r) => r.kind === 'line' && r.person === person);
/** A scene may have short pages in it (core/screen.js, joinShort): what was made for those belongs to it. */
const madeFor = (page, r) => r.page === page.id || Boolean(page.joined?.some((p) => p.id === r.page));
export const aloudOf = (page) => rows((r) => r.kind === 'aloud' && madeFor(page, r));
export const soundsOf = (page) => rows((r) => r.kind === 'sound' && madeFor(page, r));
