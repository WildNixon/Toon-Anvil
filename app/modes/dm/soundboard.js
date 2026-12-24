/**
 * One sound for the moment: found in a free library or made to order.
 *
 * Both need the DM's own key, so nothing is asked of either service until the
 * DM presses a button. What was found or made stays here until the page is
 * closed. Something made cost money, so it can be saved as a file.
 */

import { el, toast } from '../../core/store.js';
import { capabilities, dealFor, dealName, generateSound, inCents, onTerms, searchSounds } from '../../core/providers.js';
import * as audio from '../../core/audio.js';

const SECONDS = 4;
let open = false;
let caps = null;
let busy = '';
let found = [];
let playing = null;

// This one plays beside the audio core, so it is told of the volume here.
audio.onChange(() => { if (playing) playing.audio.volume = audio.volume(); });

function hush() {
  if (!playing) return;
  playing.audio.pause();
  playing = null;
}

function play(sound, redraw) {
  const again = playing?.sound === sound;
  hush();
  if (!again) {
    const a = new Audio(sound.src);
    a.volume = audio.volume();
    const mine = { sound, audio: a };
    playing = mine;
    const over = () => { if (playing === mine) { playing = null; redraw(); } };
    a.addEventListener('ended', over);
    a.play().catch(() => { toast('That sound would not play', 'bad'); over(); });
  }
  redraw();
}

async function ask(kind, words, redraw, shown) {
  if (!words) { toast('Say what it should sound like first', 'warn'); return; }
  if (busy) return;
  busy = kind;
  redraw();
  const r = await onTerms('table_sfx', (agreed) => (kind === 'find'
    ? searchSounds({ query: words, limit: 6, capability: 'table_sfx', agreed })
    : generateSound({ prompt: words, seconds: SECONDS, capability: 'table_sfx', agreed })), { how: kind, shown, words });
  busy = '';
  if (!r.ok) toast(r.reason, 'bad');
  else if (kind === 'make') {
    found = [{ name: words, src: r.audio, credit: 'Made for this table', made: true }, ...found];
  } else {
    const hits = (r.results || []).filter((s) => /^https:\/\//.test(s.preview || ''))
      .map((s) => ({ name: s.name, src: s.preview, credit: s.attribution, seconds: s.seconds }));
    if (!hits.length) toast(`Nothing found for "${words}"`, 'warn');
    found = [...found.filter((s) => s.made), ...hits];
  }
  redraw();
}

export function soundboard(redraw) {
  const box = el('div', { style: 'margin-top:12px' });
  if (!open) {
    box.append(el('button', {
      class: 'act small ghost',
      onClick: async () => { open = true; redraw(); caps = await capabilities(); redraw(); },
    }, 'Find or make a sound'));
    return box;
  }
  // A key or a choice made in Settings since is a new answer.
  capabilities().then((c) => { if (c !== caps) { caps = c; redraw(); } });
  const chosen = caps?.jobs?.table_sfx;
  const words = el('input', {
    type: 'text', placeholder: 'a portcullis dropping',
    'aria-label': 'What it should sound like', 'data-keep': 'sound-words',
  });
  box.append(words);
  const has = (id) => Boolean(caps?.providers?.[id]?.configured) && (!chosen || chosen.service === id);
  const deal = { find: dealFor(caps, 'table_sfx', 'find'), make: dealFor(caps, 'table_sfx', 'make') };
  box.append(el('div', { class: 'btnrow', style: 'margin-top:8px' },
    el('button', {
      class: 'act small', disabled: Boolean(busy) || !has('freesound'),
      onClick: () => ask('find', words.value.trim(), redraw, deal.find),
    }, busy === 'find' ? 'Looking...' : 'Find one'),
    el('button', {
      class: 'act small ghost', disabled: Boolean(busy) || !has('elevenlabs'),
      onClick: () => ask('make', words.value.trim(), redraw, deal.make),
    }, busy === 'make' ? 'Making it...' : `Make one${deal.make ? ` (${inCents(deal.make.cents)})` : ''}`)));
  const to = [deal.find && has('freesound') && `Find one sends your words to ${dealName(deal.find)}.`,
    deal.make && has('elevenlabs') && `Make one sends them to ${dealName(deal.make)}.`].filter(Boolean);
  if (to.length) box.append(el('p', { class: 'welcome-fine', style: 'margin-top:6px' }, to.join(' ')));
  if (!caps) box.append(el('p', { class: 'welcome-fine' }, 'Checking what is connected...'));
  else if (chosen) {
    box.append(el('p', { class: 'welcome-fine', style: 'margin-top:6px' }, has(chosen.service)
      ? `You chose ${caps.providers[chosen.service].label} for sounds, in Settings.`
      : `You chose ${caps.providers[chosen.service]?.label || chosen.service} for sounds, and its key is gone. Settings can change that.`));
  } else if (!has('freesound') || !has('elevenlabs')) {
    box.append(el('p', { class: 'welcome-fine', style: 'margin-top:6px' },
      [!has('freesound') && 'Finding needs a free Freesound key.',
        !has('elevenlabs') && 'Making needs an ElevenLabs key.',
        'Add a key in Settings, under Sound.'].filter(Boolean).join(' ')));
  }
  for (const s of found) {
    const on = playing?.sound === s;
    const row = el('div', {
      style: 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:6px 0;'
        + 'border-bottom:1px solid var(--etch)',
    });
    row.append(el('button', {
      class: `act small${on ? '' : ' ghost'}`, 'aria-pressed': String(on),
      'aria-label': `${on ? 'Stop' : 'Play'} ${s.name}`,
      onClick: () => play(s, redraw),
    }, on ? 'Stop' : 'Play'));
    row.append(el('span', { style: 'flex:1;min-width:120px;font-size:13px' },
      s.name + (s.seconds ? ` (${s.seconds} s)` : ''),
      el('span', { class: 'muted', style: 'display:block;font-size:11px' }, s.credit)));
    if (s.made) {
      row.append(el('a', {
        class: 'act small ghost', href: s.src,
        download: `${s.name.replace(/\W+/g, '-').slice(0, 40) || 'sound'}.mp3`,
      }, 'Save'));
    }
    box.append(row);
  }
  return box;
}
