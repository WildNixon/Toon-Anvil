/**
 * What a DM does with a campaign as a whole, from the row's menu and from the
 * two boards of its end (wind-down.js): finish it, play on, save it as a file,
 * open one, put it away, take it out again, delete it.
 *
 * What is allowed is decided by the server (tools/ending.py). Its words are
 * shown as they are. With no server there is no shelf to put a campaign on:
 * then a file of it can be saved and opened, and the rest is not offered.
 */

import { el, getState, saveFile, setState, toast } from '../../core/store.js';
import { compendium, db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { changeCampaign, listCampaigns, readAway, setActive, toPlay } from '../../core/campaign.js';
import { countOf } from '../../core/transfer.js';
import { MOST, makeCampaignFile, openCampaignFile, ownIn, planOpen, readCampaignFile } from '../../core/campaign-file.js';
import { askSheet } from '../../ui/kit.js';
import { VERSION } from '../../version.js';

/** Is there somewhere a campaign can be put away? */
export const canPutAway = () => db.mode === 'server';

// Our own saves come over no wire: the open screen reads it again.
const told = () => live.wake('campaigns');
const bad = (err) => { toast(err?.message || String(err), 'bad'); return false; };

const pending = new Set();
/** A save that is on its way. What is done with the whole campaign waits for it. */
export function onItsWay(save) {
  pending.add(save);
  save.finally(() => pending.delete(save)).catch(() => {});
  return save;
}

/** Resolves when none is. */
export const allIn = () => Promise.allSettled([...pending]);

let busy = false;
/** One at a time, whichever button it was. False when it did not happen, and it says so. */
async function once(work, { needs = false } = {}) {
  if (needs && !canPutAway()) return bad(new Error('That needs the Toon Anvil server. This device is working by itself now.'));
  if (busy) return false;
  busy = true;
  try { await allIn(); return await work() ?? true; } catch (err) { return bad(err); } finally { busy = false; told(); }
}

const changeLife = (campaign, change) => once(() => changeCampaign(campaign, (c) => { c.life = change({ ...(c.life && typeof c.life === 'object' ? c.life : {}) }); }));

/** The DM's word that it is over. */
export const finish = (campaign) => changeLife(campaign, (life) => ({ ...life, finishedAt: life.finishedAt || new Date().toISOString() }));
/** Not done after all. What was written for the end stays, and players have none of it until it is finished again. */
export const playOn = (campaign) => changeLife(campaign, ({ finishedAt, ...life }) => life);

export const putAway = (campaign) => once(async () => {
  await db.campaignAct('away', campaign.id);
  // The next one is chosen by the DM. Until then this one stands here, to be read.
  readAway(campaign.id);
  toast(`${campaign.name} is put away`, 'ok');
}, { needs: true });

export const takeOut = (campaign) => once(async () => {
  await db.campaignAct('back', campaign.id);
  await setActive(campaign.id);
  toast(`${campaign.name} is back in play`, 'ok');
}, { needs: true });

/** Look at one that is put away. Nothing is saved by it. */
export function lookAt(campaign) { readAway(campaign.id); told(); }

/** What belongs to it, in numbers: { counts, events, heroes, saved, fileAt }. Null with no server. */
export const holds = (campaign) => (canPutAway() ? db.campaignHolds(campaign.id) : Promise.resolve(null));

const fileName = (name) => String(name || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'campaign';
const names = (list) => list.map(([kind, id]) => `${kind}/${id}`).sort().join();

/** Said while the picture can still be saved: this file is what lets the campaign be deleted. True when the DM wants the file all the same. */
function askAboutPictures(of) {
  const some = [...new Set(of)];
  const more = some.length > 6 ? ` and ${some.length - 6} more` : '';
  return askSheet(of.length === 1 ? 'One picture will not be in it' : `${of.length} pictures will not be in it`, (done) => [
    el('p', {}, `Only an address on the web is here for: ${some.slice(0, 6).join(', ')}${more}. When you open the file, there is no picture.`),
    el('p', {}, 'To keep a picture, save it to this computer first and add it again from there.'),
    el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Save the file all the same')], 'Not yet');
}

/**
 * A file of this campaign alone. The server is told only when nothing changed while it was made.
 * It goes to the downloads. With `put` it goes where that puts it, and nothing is asked: { text, left } it is given,
 * `left` being the pictures that are only an address on the web.
 */
async function writeFile(campaign, put = null) {
  let asked = false;
  for (let tries = 0; ; tries += 1) {
    // eslint-disable-next-line no-await-in-loop
    const before = await holds(campaign);
    // eslint-disable-next-line no-await-in-loop
    const file = await makeCampaignFile(db, campaign.id, VERSION);
    if (before && names(before.records) !== names(ownIn(file)) && tries < 2) continue;
    if (before && names(before.records) !== names(ownIn(file))) throw new Error('The file would not hold everything of the campaign. Nothing was saved. Try again.');
    const text = JSON.stringify(file);
    // What the app would not open again is no copy to rely on.
    const again = readCampaignFile(text);
    if (again.error) throw new Error(`No file was saved, because it could not be opened again. ${again.error.replace(' Nothing was changed.', '')}`);
    // eslint-disable-next-line no-await-in-loop
    if (again.web && !put && !asked && !await askAboutPictures(again.webOf)) return false;
    asked = true;
    // eslint-disable-next-line no-await-in-loop
    if (before && (await holds(campaign)).mark !== before.mark && tries < 2) continue;
    // eslint-disable-next-line no-await-in-loop
    if (put) await put({ text, left: again.web ? again.webOf.length : 0 });
    else saveFile(`${fileName(campaign.name)}-campaign-${file.exportedAt.slice(0, 10)}.json`, new Blob([text], { type: 'application/json' }));
    // eslint-disable-next-line no-await-in-loop
    if (before) await db.campaignAct('filed', campaign.id, { mark: before.mark });
    // eslint-disable-next-line no-await-in-loop
    else await changeCampaign(campaign, (c) => { c.life = { ...(c.life || {}), fileAt: file.exportedAt }; });
    if (!put) toast('The file is with your downloads. It holds your secrets too, so do not hand it to a player.', 'ok');
    return true;
  }
}
export const saveToFile = (campaign) => once(() => writeFile(campaign));

/** The same file into the DM's folder, when the table closes or by a press: { ok, words }, `again` where a press can still do it, `leave` where the browser's word is what is missing. */
export async function saveInFolder(campaign, { asked = false, most = 60000 } = {}) {
  const place = await import('../../core/campaign-folder.js');
  const at = await place.folder();
  if (!at) return null;
  const may = asked ? await place.askLeave(at) : await place.mayWrite(at);
  if (may !== 'granted') {
    return { ok: false, again: true, leave: true, words: asked ? `The browser did not let the app write in the folder ${at.name}. The campaign's file was not saved.`
      : `The campaign's file is not saved yet. The browser wants your word again before the app may write in the folder ${at.name}.` };
  }
  let late = false;
  let wrote = null;
  let clock = 0;
  try {
    await Promise.allSettled([...pending]);
    await Promise.race([writeFile(campaign, async ({ text, left }) => {
      // It arrived, and in this one breath it is decided: it counts, or it was too late and goes again.
      await place.writeThere(at, campaign, text, { mayStay: (name) => { if (!late) wrote = { name, left }; return !late; } });
    }), new Promise((_, no) => { clock = setTimeout(() => { late = true; no(new Error('It took too long.')); }, most); })]);
  } catch (err) {
    if (!wrote) return { ok: false, again: true, words: `The campaign's file was not saved. ${err?.message || err}` };
  } finally { clearTimeout(clock); told(); }
  return { ok: true, words: `The campaign's file is saved in ${at.name}: ${wrote.name}. It holds your secrets too.${wrote.left ? ` ${wrote.left === 1 ? 'One picture is' : `${wrote.left} pictures are`} only an address on the web, and not in it.` : ''}` };
}

/** For good. The server asks for the name, and that a file of it as it is now was saved. */
export const deleteForGood = (campaign, name) => once(async () => {
  await db.campaignAct('delete', campaign.id, { name });
  readAway(null);
  toast(`${campaign.name} is deleted`, 'ok');
}, { needs: true });

/* ------------------------------------------------------------------ */
/* opening a file                                                      */
/* ------------------------------------------------------------------ */

/** What is in it, as words: "3 pages, 2 maps". */
const inIt = (file) => Object.entries(file.records).filter(([k]) => k !== 'campaigns' && file.records[k].length).map(([k, r]) => countOf(k, r.length)).join(', ');

/** What happens to the heroes that are here already. */
const said = (heroes, one, more) => (heroes.length ? el('p', {}, `${heroes.map((h) => h.name).join(', ')} ${heroes.length === 1 ? one : more}`) : null);

/** Choose a file of one campaign, and open it. */
export function openFile() {
  const input = el('input', { type: 'file', accept: '.json,application/json', 'aria-label': 'A campaign file' });
  input.addEventListener('change', () => { const [chosen] = input.files || []; if (chosen) takeFile(chosen); });
  input.click();
  return input;
}

export const takeFile = (chosen) => once(async () => {
  if (session.isOpen()) throw new Error('Close the table before you open a campaign file.');
  if (chosen.size > MOST.bytes) throw new Error('That file is too big to be one campaign. Nothing was changed.');
  const file = readCampaignFile(await chosen.text(), [...await compendium('classes'), ...(getState().homebrew || []).filter((h) => h.kind === 'class')].map((c) => c.id));
  if (file.error) throw new Error(file.error);
  let plan = await planOpen(db, file);
  const { name } = file.campaign;
  const lines = [`It holds ${inIt(file) || 'the campaign alone'}, and ${countOf('events', file.events.length)}.`,
    ...(file.odd.length ? [`The class of ${file.odd.join(', ')} is not here. The hero comes back, and the class counts once it is added.`] : []),
    ...(file.web ? [`${file.web === 1 ? 'One picture in it is' : `${file.web} pictures in it are`} only an address on the web, and left out. Everything else comes in.`] : [])];
  const answer = await askSheet(plan.here ? `${plan.here.name || 'This campaign'} is here already` : `Open ${name || 'this campaign'}?`, (done) => [
    ...lines.map((x) => el('p', {}, x)),
    ...(plan.here ? [el('p', {}, 'Nothing that is here is replaced. A copy stands beside it, with heroes of its own.')] : [
      said(plan.stay.filter((h) => plan.back.includes(h.id)), 'is here already, and goes back into it. Nothing else about them changes.', 'are here already, and go back into it. Nothing else about them changes.'),
      said(plan.stay.filter((h) => !plan.back.includes(h.id)), 'is here already and stays as they are now, outside this campaign.', 'are here already and stay as they are now, outside this campaign.')]),
    el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(plan.here ? 'copy' : 'open') }, plan.here ? 'Open it as a copy' : 'Open it')],
  plan.here ? 'Stop. Leave it as it is' : 'Cancel');
  if (!answer) return false;
  if (answer === 'copy') plan = await planOpen(db, file, { copy: true });
  toast('Opening it...', 'ok');
  const made = await openCampaignFile(db, plan);
  setState({ characters: await db.list('characters').catch(() => getState().characters) });
  await setActive(made.id);
  toast(`${made.name} is open`, 'ok');
  return true;
});

/** The campaigns somebody could go on with. */
export const others = async (campaign) => toPlay(await listCampaigns()).filter((c) => c.id !== campaign?.id && !c._error);
