/**
 * Settings for what is free and needs no service: the screen that stays awake,
 * the folder the campaign's file goes into, and which free programs run on this
 * computer. The DM's, all of it. What a browser cannot do is said once, plainly.
 */

import { el, getState, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { activeCampaign } from '../../core/campaign.js';
import { canStayAwake, setAwake, wantsAwake } from '../../core/awake.js';
import { canFolder, folder, forgetFolder, pickFolder } from '../../core/campaign-folder.js';
import { canListen } from '../../core/speak.js';
import { whisperHere } from '../../core/spoken.js';

const line = (text, style = '') => el('p', { class: 'muted', style: `font-size:14px;margin:6px 0 0;${style}` }, text);
const button = (words, onClick, act, ghost = true) => el('button', { type: 'button', class: `act ${ghost ? 'ghost ' : ''}small`, 'data-act': act, 'data-keep': act, onClick }, words);

let place;                 // the folder, null for none, undefined until it is read
let whisper;               // what the server says of whisper.cpp, or undefined
let busy = false;
let last = '';             // what became of the last press

/** The folder may be chosen and whisper started in another window, so both are looked up with each visit. */
export async function readFree(redraw) {
  const was = JSON.stringify([place?.name, whisper]);
  [place, whisper] = await Promise.all([folder(), whisperHere()]);
  if (was !== JSON.stringify([place?.name, whisper])) redraw();
}
export function forgetFree() { place = whisper = undefined; last = ''; }

async function press(redraw, work) {
  if (busy) return;
  busy = true;
  try { await work(); } catch (err) { last = ''; toast(err.message || String(err), 'bad'); }
  busy = false;
  redraw();
}

function awakePart(redraw) {
  if (!canStayAwake()) return [el('h3', {}, 'The screen'), line('This browser, or this address, does not let the app keep the screen awake. Set it in your computer for the evening.')];
  const on = wantsAwake();
  return [el('h3', {}, 'The screen'),
    el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(on), 'data-act': 'awake', 'data-keep': 'awake', onClick: async () => { await setAwake(!on); redraw(); } }, 'Keep the screen awake while a session runs'),
    line('It is for this device, and ends when the table closes. A battery that is nearly empty can still turn the screen off.')];
}

function folderPart(redraw) {
  const head = el('h3', { style: 'margin-top:18px' }, "A folder for the campaign's file");
  if (!canFolder()) return [head, line("This browser cannot write into a folder. After a session, one press saves the campaign's file with your downloads.")];
  if (place === undefined) return [head, line('Looking it up.')];
  const pick = () => press(redraw, async () => { const got = await pickFolder(); if (got) { place = got; last = ''; } });
  if (!place) {
    return [head, line('Choose a folder, and each time you close the table after a session the file of that campaign is saved there, with the date in its name. The last ten stay. The file holds your secrets too.'),
      el('div', { class: 'btnrow', style: 'margin-top:8px' }, button('Choose a folder', pick, 'folder:pick', false))];
  }
  return [head, el('p', { style: 'margin:6px 0 0' }, `It goes into the folder ${place.name}.`),
    line('Each time you close the table after a session, with the date in its name. The last ten of a campaign stay. The app deletes only files it wrote there itself.'),
    last ? el('p', { role: 'status', style: 'margin:6px 0 0' }, last) : null,
    el('div', { class: 'btnrow', style: 'margin-top:8px' },
      button('Save it there now', () => press(redraw, async () => {
        const campaign = await activeCampaign();
        if (!campaign) throw new Error('There is no campaign yet.');
        last = (await (await import('../dm/campaign-acts.js')).saveInFolder(campaign, { asked: true }))?.words || '';
      }), 'folder:now'),
      button('Choose another folder', pick, 'folder:pick'),
      button('Stop saving there', () => press(redraw, async () => { await forgetFolder(); place = null; last = ''; toast('The files that are there stay there.', 'ok'); }), 'folder:forget'))];
}

export function eveningPanel(redraw) {
  return el('div', { class: 'panel rivets', id: 'evening' }, el('span', { class: 'lvl' }, 'The evening'), ...awakePart(redraw),
    ...(db.mode === 'server' && !getState().ephemeral ? folderPart(redraw) : []));
}

/* ---- the free programs on this computer, in the Helpers card ---- */

const row = (name, on, does, ...how) => el('div', { 'data-program': name, style: 'display:flex;gap:12px;align-items:flex-start;padding:8px 0;border-bottom:1px solid var(--etch)' },
  el('div', { style: 'flex:1;min-width:0' }, el('strong', {}, name), line(does, 'margin:0'), ...(on ? [] : how.map((x) => line(x, 'margin:2px 0 0')))),
  el('span', { class: `chip${on ? ' ok' : ''}` }, on ? 'Found' : 'Not found'));

/** `ctx.caps` says of the two that connectors.py looks for. */
export function programs(ctx) {
  const { caps } = ctx;
  const has = (id) => Boolean(caps.providers?.[id]?.configured);
  const at = whisper?.at || 'http://127.0.0.1:8080';
  return [el('h3', { style: 'margin-top:18px' }, 'Free programs on this computer'),
    line('Each is free, and the app works without it. It looks for them on this computer and installs nothing.'),
    row('Ollama', has('ollama') && !caps.ollamaElsewhere, 'Writes, with a model of your own.', caps.ollamaElsewhere ? `Yours runs on another computer, ${caps.ollamaElsewhere}.` : 'Install Ollama, start it and pull a model.'),
    row('Stable Diffusion', has('sd-local'), 'Draws pictures.', 'Start Automatic1111 with --api.'),
    row('whisper.cpp', Boolean(whisper?.found), whisper?.found && !canListen() ? 'Writes down the note you speak. This device lets no page use its microphone here, so open the app on the computer it runs on.' : 'Writes down the note you speak. Hold V on your screen.',
      ...(whisper?.elsewhere ? ['WHISPER_URL names another computer. Your voice stays on this one, so it is not used.']
        : ['Get whisper.cpp and one of its models from its own page, github.com/ggml-org/whisper.cpp.', `Start its program whisper-server with that model. The app looks for it at ${at}.`])),
    el('div', { class: 'btnrow', style: 'margin-top:10px' }, button('Look again', () => press(ctx.redraw, async () => { whisper = await whisperHere({ fresh: true }); await ctx.recheck(); }), 'programs:look'))];
}
