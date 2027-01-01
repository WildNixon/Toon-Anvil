/**
 * The big screen: a television, a projector, or a second window the DM casts.
 *
 * It shows the living map the DM shows and has no seat at the table. What it asks
 * the server for (/api/cast?tv=1) is the picture the players may see. Another
 * device gets in with a link from the DM's map room, or with the code of the table.
 */

import { livingMap } from './ui/living-map.js';

const KEY = 'toonanvil.tv';              // not the key of a seat: this browser may have one of those too
const EVERY = 900;
const main = document.getElementById('tv');
const make = (tag, props = {}, ...inner) => { const n = Object.assign(document.createElement(tag), props); n.append(...inner); return n; };
const store = (v) => { try { if (v === null) localStorage.removeItem(KEY); else if (v) localStorage.setItem(KEY, v); return localStorage.getItem(KEY); } catch { return v || null; } };

// The link brings it behind the #, which no server ever sees. It does not stay in the address.
const brought = /^#t=([\w-]{10,80})$/.exec(location.hash)?.[1] || null;
if (brought) history.replaceState(null, '', location.pathname);
let token = brought ? store(brought) || brought : store();

const map = livingMap({ follow: true, keys: false, label: 'The map the DM shows' });
let rev = null;
let shows = '';                          // what stands on the screen now

function say(id, ...inner) {
  if (shows === id) return;
  shows = id;
  main.replaceChildren(...inner);
}
const waiting = () => say('wait', make('p', { className: 'tv-word' }, make('strong', {}, 'Toon Anvil'), 'The DM shows nothing now. It comes by itself.'));

function askCode() {
  if (shows === 'code') return;
  const input = make('input', { type: 'text', id: 'tv-code', autocomplete: 'off', spellcheck: false, maxLength: 20 });
  const bad = make('p', { className: 'tv-bad', role: 'alert' });
  const form = make('form', {}, make('label', { htmlFor: 'tv-code' }, 'The code of the table'), input, make('button', { type: 'submit' }, 'Show the map here'), bad);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const res = await fetch('./api/cast/screen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: input.value }) });
      const got = await res.json();
      if (!res.ok || !got.token) { bad.textContent = got.error || 'That did not work. Try again.'; return; }
      token = store(got.token) || got.token;
      rev = null;
      waiting();
      look();
    } catch { bad.textContent = 'The game is not answering. Check the wifi, or ask the DM.'; }
  });
  say('code', form);
  input.focus();
}

let timer = null;
let asks = 0;
async function look() {
  clearTimeout(timer);
  const mine = asks += 1;
  let wait = EVERY;
  const stop = new AbortController();
  const clock = setTimeout(() => stop.abort(), 8000);      // one that hangs is no reason to stand still
  try {
    const res = await fetch(`./api/cast?tv=1${rev === null ? '' : `&since=${rev}`}`, { headers: token ? { 'X-Toon-Token': token } : {}, cache: 'no-store', signal: stop.signal });
    const got = await res.json();
    if (mine !== asks) return;
    if (res.status === 401 || res.status === 403) { rev = null; askCode(); wait = 4000; } else if (res.ok && !got.same) {
      rev = got.rev;
      if (got.on && got.picture) { say('map', map.node, full); map.draw(got.picture); } else waiting();
    }
  } catch {
    if (mine !== asks) return;
    // What stands there stays: the wifi comes back, and a dark screen helps nobody.
    if (shows !== 'map' && shows !== 'code') say('lost', make('p', { className: 'tv-word' }, 'The game is not answering. This screen tries again by itself.'));
    wait = 3000;
  } finally { clearTimeout(clock); }
  timer = setTimeout(look, wait);
}

const full = make('button', { type: 'button', className: 'tv-full' }, 'Full screen');
full.addEventListener('click', () => { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen?.().catch(() => {}); });
document.addEventListener('fullscreenchange', () => { full.textContent = document.fullscreenElement ? 'Leave full screen' : 'Full screen'; });
let still = null;
addEventListener('pointermove', () => {
  document.body.classList.add('is-moved');
  document.body.classList.remove('is-still');
  clearTimeout(still);
  still = setTimeout(() => { document.body.classList.remove('is-moved'); document.body.classList.toggle('is-still', shows === 'map'); }, 2500);
});
// A screen in front of a table does not go to sleep.
const awake = () => { if (!document.hidden) navigator.wakeLock?.request('screen').catch(() => {}); };
document.addEventListener('visibilitychange', () => { awake(); if (!document.hidden) look(); });
awake();
waiting();
look();
