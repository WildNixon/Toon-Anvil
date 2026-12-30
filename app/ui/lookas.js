/**
 * SEE IT AS A PLAYER - the game as one seat has it, for the DM.
 *
 * It is the player's own app, in a frame over the desk, and every answer it
 * gets is the one the server gives that seat: `?as=` on each question, which
 * only the DM may ask (_look_as in serve.py). No rule about who sees what is
 * in here, or anywhere else in the browser.
 *
 * open()     on the desk: the bar and the frame. The desk stands behind it as
 *            it was, half-typed words and all.
 * install()  in the frame, before anything is read: questions say who asks,
 *            nothing is written, and the browser remembers nothing of it.
 */

import { el, getState } from '../core/store.js';
import * as session from '../core/session.js';

/* ------------------------------------------------------------------ */
/* on the desk                                                         */
/* ------------------------------------------------------------------ */

let last = null;      // whom the DM looked as before

/** Everybody to look as: players by their seat, then the heroes nobody plays. */
function choices() {
  const heroes = getState().characters || [];
  const nameOf = (id) => heroes.find((c) => c.id === id)?.name;
  const seats = session.isOpen() ? (session.current()?.profiles || []).filter((p) => p.role === 'player') : [];
  const played = new Set(seats.flatMap((p) => p.characterIds || []));
  return [
    ['Players', seats.map((p) => {
      const plays = (p.characterIds || []).map(nameOf).filter(Boolean).join(', ');
      return { id: p.id, name: p.name, label: plays ? `${p.name} (${plays})` : p.name };
    })],
    [seats.length ? 'Heroes nobody plays now' : 'Heroes', heroes.filter((c) => !played.has(c.id))
      .map((c) => ({ id: c.id, name: c.name || 'Unnamed', label: c.name || 'Unnamed' }))],
  ].filter(([, list]) => list.length);
}

/** `mode` is the place it opens at. */
export function open(mode = 'table') {
  if (document.querySelector('.look-as')) return;
  const groups = choices();
  const all = groups.flatMap(([, list]) => list);
  if (!all.length) return;
  let now = all.find((x) => x.id === last) || all[0];
  const from = document.activeElement;
  const desk = document.querySelector('#app');

  const frame = el('iframe', {});
  const name = el('strong', {});
  const show = (one, mode) => {
    now = one;
    last = one.id;
    name.textContent = `You see what ${one.name} sees`;
    frame.title = `The game as ${one.name} sees it`;
    sheet.setAttribute('aria-label', name.textContent);
    const url = new URL(window.location.pathname, window.location.href);
    url.searchParams.set('as', one.id);
    url.hash = mode;
    frame.src = url.href;
  };
  const pick = el('select', { 'aria-label': 'Whose view', onChange: () => {
    // The same screen, for somebody else.
    let mode = '';
    try { mode = frame.contentWindow.location.hash.slice(1); } catch { /* it did not load */ }
    show(all.find((x) => x.id === pick.value), mode || 'table');
  } }, groups.map(([label, list]) => el('optgroup', { label },
    list.map((x) => el('option', { value: x.id, selected: x === now }, x.label)))));
  const shut = () => {
    window.removeEventListener('keydown', esc, true);
    sheet.remove();
    desk.inert = false;
    if (from?.isConnected) from.focus({ preventScroll: true });
  };
  const back = el('button', { type: 'button', class: 'act', onClick: shut }, 'Back to the desk');
  const sheet = el('div', { class: 'look-as', role: 'dialog', 'aria-modal': 'true' },
    el('div', { class: 'look-bar' }, el('div', { class: 'grow' }, name,
      el('span', {}, 'Nothing can be changed here. What a player keeps with "Only me" is not shown on a DM\'s screen, here or anywhere.')),
    pick, back), frame);
  const esc = (e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); shut(); } };
  window.addEventListener('keydown', esc, true);
  frame.addEventListener('load', () => {
    try { frame.contentWindow.addEventListener('keydown', esc, true); } catch { /* it did not load */ }
  });
  desk.inert = true;
  show(now, mode);
  document.body.append(sheet);
  back.focus();
}

/* ------------------------------------------------------------------ */
/* in the frame                                                        */
/* ------------------------------------------------------------------ */

// What changed, and whether the server is there. They are asked without a
// seat by every phone, and say the same to all of them.
const WITHOUT = /^\/api\/(changes|stream|health)$/;
const SERVED = /^\/(api|library|drop|samples)\//;

/** False when this is not a frame of the desk: then there is no bar and no way back. */
export function install(who) {
  if (window.parent === window) return false;
  const ask = window.fetch.bind(window);
  window.fetch = (what, opts = {}) => {
    const url = new URL(typeof what === 'string' || what instanceof URL ? what : what.url, window.location.href);
    if (!SERVED.test(url.pathname) || WITHOUT.test(url.pathname)) return ask(what, opts);
    const method = (opts.method || what.method || 'GET').toUpperCase();
    if (method !== 'GET') {
      // The server refuses it as well. This is so that nothing is even sent.
      return Promise.resolve(new Response(JSON.stringify({ error: 'You are only looking. Nothing is changed here.' }),
        { status: 403, headers: { 'Content-Type': 'application/json' } }));
    }
    url.searchParams.set('as', who);
    return ask(url.href, opts);
  };
  // The frame shares its storage with the desk, which has a seat, a hero and
  // a screen of its own in there.
  const deaf = () => {};
  for (const name of ['setItem', 'removeItem', 'clear']) Storage.prototype[name] = deaf;
  return true;
}
