/**
 * "Your own sounds": for each sound the app plays, hear it, have one made with
 * the DM's own key, keep it or go back to the free one. What is kept stays on
 * this computer (tools/soundpack.py) and every phone at the table plays it.
 */

import { el, toast } from '../../core/store.js';
import * as audio from '../../core/audio.js';
import * as sfx from '../../core/sfx.js';
import { rounded } from '../../core/ownbeds.js';
import { authHeaders, serverBase } from '../../core/db.js';
import { BEDS, OWN_BEDS, dealFor, dealName, generateSound, inCents, onTerms } from '../../core/providers.js';

const SETS = [['A', 'In place of a free one'], ['B', 'New: silent until you have one'], ['D', 'By damage, by school, and more of the same'],
  ['F', 'New: for the world, the table rules and the evening'], ['C', 'Loops for the Ambience']];
const LOUD = 0.16;          // what the free ones come to

const label = (id) => (BEDS[id] || OWN_BEDS[id] || sfx.STINGS[id] || sfx.OWN[id])?.label || id;
const free = (id) => (id in BEDS ? 'Made by the browser' : id in sfx.STINGS ? 'The free one' : null);

async function ask(path, body = null) {
  const res = await fetch(`${serverBase()}${path}`, { headers: { 'Content-Type': 'application/json', ...authHeaders() },
    ...(body ? { method: 'POST', body: JSON.stringify(body) } : {}) });
  const said = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(said.error || `server said ${res.status}`);
  return said;
}

/** Where a sound begins, how long it is good for, and how loud to play it. */
export function measure(buf, want) {
  const x = buf.getChannelData(0);
  const step = Math.floor(buf.sampleRate / 100);
  const parts = [];
  let peak = 0;
  for (let i = 0; i + step <= x.length; i += step) {
    let sum = 0; let top = 0;
    for (let k = i; k < i + step; k += 1) { sum += x[k] * x[k]; top = Math.max(top, Math.abs(x[k])); }
    parts.push({ rms: Math.sqrt(sum / step), top });
    peak = Math.max(peak, top);
  }
  if (peak < 0.001) return null;                     // nothing on it
  const first = parts.findIndex((p) => p.top > peak * 0.05);
  const start = Math.max(0, first / 100 - 0.005);
  const length = Math.min(want, buf.duration - start);
  // The quiet end of a bell is no measure of how loud the bell is.
  const loud = parts.slice(first, first + Math.ceil(length * 100)).map((p) => p.rms).sort((a, b) => b - a);
  const top = loud.slice(0, Math.max(1, Math.ceil(loud.length / 2)));
  const rms = Math.sqrt(top.reduce((n, v) => n + v * v, 0) / top.length);
  const round = (n) => Math.round(n * 1000) / 1000;
  return { start: round(start), length: round(length), volume: round(Math.max(0.1, Math.min(4, LOUD / rms, 1 / peak))) };
}

let stop = null;
function hush() { stop?.(); stop = null; }

/** Play what was made and not kept yet, as it would sound. */
function tryOut(ctx, made, loop) {
  hush();
  const src = ctx.createBufferSource();
  const g = ctx.createGain();
  if (loop) {
    const bed = rounded(ctx, made.buf);
    src.buffer = bed.round; src.loop = true; g.gain.value = bed.gain;
  } else { src.buffer = made.buf; g.gain.value = 0.36 * made.about.volume; }
  src.connect(g).connect(audio.master());
  src.start(0, loop ? 0 : made.about.start);
  src.stop(ctx.currentTime + (loop ? 12 : made.about.length));
  stop = () => { try { src.stop(); } catch { /* over */ } };
}

function row(id, about, told) {
  const box = el('details', { class: 'own-sound', 'data-sound': id });
  const loop = Boolean(about.loop);
  let mine = told();
  let made = null;
  let deal = null;
  let busy = false;
  const state = () => (mine ? `Yours${mine.made ? `, ${mine.made}` : ''}` : free(id) || 'None yet');
  const says = el('span', { class: 'muted' }, state());
  box.append(el('summary', {}, el('strong', {}, label(id)), ' ', says));
  const body = el('div', {});
  box.append(body);

  const words = el('textarea', { rows: 3, 'aria-label': `What ${label(id)} should sound like` });
  const long = el('input', { type: 'number', min: '0.5', max: '30', step: '0.1', style: 'width:6em', 'aria-label': `Seconds of ${label(id)}` });
  const seconds = () => Math.max(0.5, Math.min(30, Number(long.value) || about.ask));
  // The price goes by the length, so it is asked for the length that is there.
  const price = async () => {
    deal = null;
    draw();
    try {
      const said = await ask(`/api/providers?seconds=${seconds()}`);
      deal = dealFor(said, 'table_sfx', 'make') || { refusal: said.willDo?.table_sfx?.make?.refusal || 'Making needs an ElevenLabs key.' };
    } catch (err) { deal = { refusal: err.message }; }
    draw();
  };
  long.addEventListener('change', price);

  const hearIt = async () => {
    const ctx = audio.unlock();
    if (!ctx) { toast('This browser cannot play sound', 'bad'); return; }
    try {
      if (made) { tryOut(ctx, made, loop); return; }
      const buf = await (mine ? sfx.ownBytes(id).then((b) => sfx.decode(ctx, b)) : sfx.load(id).then((got) => got.buf));
      tryOut(ctx, { buf, about: mine ? { start: mine.start || 0, length: mine.length || buf.duration, volume: mine.volume ?? 1 }
        : { start: 0, length: buf.duration, volume: 1 } }, loop);
    } catch { toast('That one could not be played', 'bad'); }
  };
  const makeIt = async () => {
    const prompt = words.value.trim();
    if (!prompt) { toast('Say what it should sound like first', 'warn'); return; }
    const ctx = audio.unlock();
    if (!ctx) { toast('This browser cannot play sound', 'bad'); return; }
    busy = true;
    draw();
    const r = await onTerms('table_sfx', (agreed) => generateSound({ prompt, seconds: seconds(), influence: about.influence, loop: loop || undefined,
      capability: 'table_sfx', agreed }), { how: 'make', shown: deal, words: prompt, seconds: seconds() });
    busy = false;
    if (!r.ok) toast(r.reason, 'bad');
    else {
      try {
        const buf = await sfx.decode(ctx, await (await fetch(r.audio)).arrayBuffer());
        const cut = loop ? { volume: 1 } : measure(buf, about.seconds);
        if (!cut) toast('That one came back silent. Try again, or other words.', 'warn');
        else {
          made = { buf, audio: r.audio, about: { ...cut, prompt, model: r.model || undefined, asked_seconds: seconds(), prompt_influence: about.influence } };
          tryOut(ctx, made, loop);
        }
      } catch { toast('What came back could not be played', 'bad'); }
    }
    draw();
  };
  const save = async (path, payload, words2) => {
    busy = true;
    draw();
    try {
      const said = await ask(path, payload);
      sfx.packIs(said.sounds);
      sfx.prefetch();
      mine = told();
      made = null;
      hush();
      toast(words2, 'ok');
    } catch (err) { toast(`Not saved: ${err.message}`, 'bad'); }
    busy = false;
    draw();
  };

  function draw() {
    says.textContent = state();
    const can = deal && !deal.refusal;
    const at = document.activeElement?.closest?.('[data-does]')?.dataset.does;
    const b = (does, text, onClick, look = 'ghost', off = false) => el('button', { type: 'button', class: `act small ${look}`, 'data-does': does, disabled: busy || off, onClick }, text);
    acts.replaceChildren(...[
      made || mine || id in sfx.STINGS ? b('hear', made ? 'Hear the new one' : 'Hear it', hearIt) : null,
      b('make', busy ? 'One moment...' : `${made ? 'Make another' : 'Make one'}${can ? ` (${inCents(deal.cents)})` : ''}`, makeIt, made ? 'ghost' : '', !can),
      made ? b('keep', 'Keep it', () => save('/api/sounds/keep', { name: id, audio: made.audio, about: made.about }, `${label(id)}: kept. Phones have it the next time they open the app.`), '') : null,
      mine ? b('back', free(id) ? 'Back to the free one' : 'Take it out', () => save('/api/sounds/drop', { name: id }, `${label(id)}: put away in data/sounds/old`)) : null,
    ].filter(Boolean));
    if (at) acts.querySelector(`[data-does="${at}"]:not(:disabled)`)?.focus();
    note.textContent = !deal ? 'Asking the price...' : deal.refusal ? deal.refusal : `Your words go to ${dealName(deal)}.`;
  }
  const acts = el('div', { class: 'btnrow', style: 'margin-top:8px' });
  const note = el('p', { class: 'muted fine' });

  box.addEventListener('toggle', () => {
    if (!box.open || body.children.length) return;
    mine = told();
    words.value = mine?.prompt || about.prompt;
    long.value = String(mine?.asked_seconds || about.ask);
    body.append(...[about.loop ? null : el('p', { class: 'muted fine' }, `Plays when: ${about.when}.`), words, el('label', {}, 'Seconds ', long), acts, note].filter(Boolean));
    price();
  });
  return box;
}

export function ownSounds() {
  const box = el('div', {}, el('p', { class: 'muted' }, 'Reading the list...'));
  (async () => {
    try {
      const [list, said] = await Promise.all([fetch('./data/sound-prompts.json').then((r) => r.json()), ask('/api/sounds')]);
      sfx.packIs(said.sounds);
      const told = (id) => () => sfx.own(id);
      const have = Object.keys(said.sounds || {}).length;
      box.replaceChildren(el('p', { class: 'muted' }, `${have} of ${Object.keys(list.sounds).length} are yours. They are files in data/sounds on the computer that runs the app, `
        + 'and every phone at the table plays them. ElevenLabs does not let single files be passed on, so do not share that folder.'),
      ...SETS.flatMap(([set, title]) => [el('h4', {}, title), ...Object.entries(list.sounds).filter(([, a]) => a.set === set).map(([id, a]) => row(id, a, told(id)))]));
    } catch (err) {
      box.replaceChildren(el('p', { class: 'form-err', role: 'alert' }, `The list could not be read: ${err.message}`));
    }
  })();
  return box;
}
