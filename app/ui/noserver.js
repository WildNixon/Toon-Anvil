/**
 * The server is not there: asking what to do, and coming back from it.
 *
 * Only for a browser that has used a server, or a page that has just come
 * from one. A copy that never had one opens straight away and sees none of
 * this. It used to be silent for everybody: a phone that lost one request at
 * the start got an empty library, and a hero made in it was never seen again.
 *
 * Mounted on <body> and in the chrome, never inside <main>, like the other
 * gates.
 */

import { el, toast } from '../core/store.js';
import {
  awayFromServer, db, forgetAway, madeWhileAway, ownComputer, serverIsBack,
} from '../core/db.js';

const ASK_MS = 3000;
const LOOK_MS = 10000;

/** What to do about it, for whoever is reading: only the DM can start it. */
export function serverAdvice() {
  return ownComputer()
    ? [el('span', {}, 'Start it again with ', el('code', {}, 'python run.py'), ' in the Toon Anvil folder. ')]
    : [el('span', {}, 'Check the wifi, or ask the DM if the game is running. ')];
}

/**
 * Ask, and keep trying while they think. Resolves to what `tryOnce` found, or
 * to null for "work on this device only".
 */
export function askForServer(tryOnce) {
  return new Promise((resolve) => {
    let over = false;
    let timer = null;
    const said = el('p', { class: 'welcome-fine', role: 'status' });
    const done = (server) => {
      if (over) return;
      over = true;
      clearTimeout(timer);
      box.remove();
      resolve(server);
    };
    const look = async (asked = false) => {
      clearTimeout(timer);
      if (asked) said.textContent = 'Trying...';
      try { done(await tryOnce()); return; } catch { /* still away */ }
      if (asked) said.textContent = 'Still no answer.';
      if (!over) { clearTimeout(timer); timer = setTimeout(look, ASK_MS); }
    };
    const box = el('div', { class: 'welcome', role: 'dialog', 'aria-modal': 'true',
      'aria-label': 'The server is not answering' },
    el('div', { class: 'welcome-card', role: 'document' },
      el('h2', {}, 'The server is not answering.'),
      el('p', {}, 'Your heroes are kept there, and they are safe. ', ...serverAdvice(),
        'This page keeps trying by itself.'),
      el('div', { class: 'btnrow join-go' },
        el('button', { class: 'act', onClick: () => look(true) }, 'Try again'),
        el('button', { class: 'act ghost', onClick: () => done(null) }, 'Work on this device only')),
      said,
      el('p', { class: 'welcome-fine' },
        'Heroes made on this device can be copied over when the server is back.')));
    document.body.append(box);
    box.querySelector('button').focus();
    timer = setTimeout(look, ASK_MS);
  });
}

/**
 * An older Toon Anvil in another tab holds the storage on this device. The
 * app goes on by itself when it is closed, and the first screen takes the
 * place of these words.
 */
export function askToCloseTab() {
  document.querySelector('#view')?.replaceChildren(el('div', { class: 'panel accent rivets', role: 'status' },
    el('h3', {}, 'Close the other Toon Anvil tab'),
    el('p', {}, 'Toon Anvil is open in another tab or window, in an older version. Close it and this page opens by itself. '
      + 'Nothing you saved is gone.')));
}

/* ------------------------------------------------------------------ */

const strip = () => document.querySelector('#notice');

function tell(words, ...buttons) {
  const box = strip();
  if (!box) return;
  box.replaceChildren(el('span', {}, words), ...buttons);
  box.hidden = false;
}

const act = (label, onClick) => el('button', { class: 'try', type: 'button', onClick }, label);

/** Working here while the server is away: say so, and say when it is back. */
export function watchForServer() {
  if (!awayFromServer()) return;
  tell('Working on this device only. The heroes on the server are not shown.');
  const look = async () => {
    if (!await serverIsBack()) { setTimeout(look, LOOK_MS); return; }
    tell('The server is back.', act('Go back to it', () => window.location.reload()));
  };
  setTimeout(look, LOOK_MS);
}

const namesOf = (heroes) => heroes.map((c) => c.name || 'Unnamed').join(', ');

/**
 * Offer the heroes made while the server was away. Nothing on the server is
 * ever replaced. `mine` takes a copied hero into this player's seat.
 */
export async function offerAwayHeroes({ mine, onCopied }) {
  if (strip()?.hidden === false) return;
  const made = await madeWhileAway().catch(() => null);
  if (!made) return;
  if (!made.fresh.length) {
    if (made.clash.length) {
      toast(`${namesOf(made.clash)}: the server's own copy was kept, not the one from this device.`, 'warn');
    }
    forgetAway();
    return;
  }
  const close = () => { strip().hidden = true; };
  tell(`Made on this device while the server was away: ${namesOf(made.fresh)}. Anything written in the Story then stays on this device.`,
    act('Copy to the server', async (e) => {
      e.currentTarget.disabled = true;
      const copied = [];
      try {
        for (const hero of made.fresh) {
          // Looked at again now: it may have arrived since the question.
          // eslint-disable-next-line no-await-in-loop
          if (!await db.get('characters', hero.id)) {
            // eslint-disable-next-line no-await-in-loop
            await db.put('characters', { ...hero });
            copied.push(hero);
          }
          // eslint-disable-next-line no-await-in-loop
          await mine(hero);
        }
      } catch (err) {
        // The strip stays, because the heroes are still only here.
        e.target.disabled = false;
        toast(err.refused ? 'Not copied yet. Ask the DM to open the forge, then try again.'
          : 'Not copied. The server did not answer, so try again.', 'bad');
        return;
      }
      forgetAway();
      close();
      toast(copied.length === 1 ? `${namesOf(copied)} is on the server now`
        : `${copied.length} heroes are on the server now`, 'ok');
      await onCopied(copied);
    }),
    act('Leave them here', () => {
      forgetAway();
      close();
      toast('They stay in this browser. Settings, Storage can switch to it.');
    }));
}
