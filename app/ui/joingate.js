/**
 * The join gate - a table is open and this browser has no seat at it.
 *
 * Two steps: join with the code the DM reads aloud, then claim a character -
 * pick an unclaimed one, make a new one (only while the forge is open), or
 * just watch. "Not now" backs out entirely; watching a table you have not
 * joined is allowed, it is only writing that needs a seat.
 *
 * Mounted on <body>, never inside <main> - the tests read <main> to decide
 * what a mode shows, and an overlay is not part of any mode. Same rule as
 * the seat welcome, and this gate outranks it: an open table decides the
 * seat, so asking "player or DM?" underneath would be noise.
 */

import { getState, setState, el } from '../core/store.js';
import { scene } from './art.js';
import { logo } from './logo.js';
import { db } from '../core/db.js';
import * as session from '../core/session.js';
import { heroPicks } from './welcome.js';
import { dmSeatButton, heldHeroes } from './seats.js';

// Six seat colours, distinct at a glance across both themes. Cosmetic
// identity is play: the colour follows this seat onto rail rows, runner
// rows and party vitals on every screen at the table.
export const SEAT_COLOURS = [
  '#b84a16', '#2f5d50', '#5b3a8e', '#1f6f8b', '#8a6a24', '#a03a5e',
];

const COLOUR_NAMES = ['orange', 'green', 'purple', 'blue', 'gold', 'rose'];

let overlay = null;
let claiming = null;              // { onDone, asked }: the step that picks a hero, and the one it asks the DM for

export function mount({ onDone, prefillCode = null }) {
  if (overlay) return;
  overlay = el('div', {
    class: 'welcome', role: 'dialog', 'aria-modal': 'true',
    'aria-label': 'Join the table',
  });
  document.body.append(overlay);
  drawJoin(onDone, prefillCode);
}

export function unmount() {
  overlay?.remove();
  overlay = null;
  claiming = null;
}

/** The table changed while the gate is up. The DM's answer about a hero ends the waiting, or the step is drawn anew. */
export function look() {
  if (!overlay || !claiming?.asked) return;
  const { onDone, asked } = claiming;
  const mine = session.me()?.characterIds || [];
  if (mine.length) { unmount(); onDone?.(mine.includes(asked) ? asked : mine[0]); } else if (session.askedFor() !== asked) drawClaim(onDone, 'The DM did not give you that hero. Ask them, or pick another.');
}

/* ------------------------------------------------------------------ */
/* before the table opens                                              */
/* ------------------------------------------------------------------ */

let room = null;
let lookedAway = false;

/**
 * Nobody is hosting yet, and this is not the DM's computer. There is one
 * thing to do, which is wait, and nothing here offers the DM's seat. The
 * shell takes this down when a table opens, and the join box follows.
 */
export function mountWaiting() {
  if (room || lookedAway) return;
  const hero = getState().character;
  room = el('div', { class: 'welcome', role: 'dialog', 'aria-modal': 'true',
    'aria-label': 'Waiting for your DM' },
  el('div', { class: 'welcome-card', role: 'document' },
    logo(), scene('first', 'waiting'), el('h2', {}, 'Waiting for your DM.'),
    el('p', { role: 'status' }, 'This page changes by itself.'),
    hero ? el('div', { class: 'btnrow join-go' }, el('button', { class: 'act ghost',
      onClick: () => { lookedAway = true; unmountRoom(); } }, `Read ${hero.name || 'my hero'}'s sheet`)) : null));
  document.body.append(room);
  room.querySelector('button')?.focus();
}

const unmountRoom = () => { room?.remove(); room = null; };

export function unmountWaiting() { lookedAway = false; unmountRoom(); }

/* ------------------------------------------------------------------ */

function card() {
  const c = el('div', { class: 'welcome-card', role: 'document' });
  overlay.innerHTML = '';
  overlay.append(c);
  return c;
}

function drawJoin(onDone, prefillCode = null) {
  const c = card();
  c.append(...[logo(), scene('first', 'welcome'), el('h2', {}, 'A table is open.')].filter(Boolean));
  c.append(el('p', {},
    prefillCode
      ? 'The link brought the code with it - just say who you are.'
      : 'The DM has a short code - ask for it and take your seat.'));

  const code = el('input', {
    type: 'text', placeholder: 'ANVIL-....', 'aria-label': 'Join code',
    value: prefillCode || false, class: 'code join-code',
    autocapitalize: 'characters', autocomplete: 'off', spellcheck: 'false',
  });
  const name = el('input', {
    type: 'text', placeholder: 'Your name', 'aria-label': 'Your name', class: 'join-name',
  });
  const err = el('p', {
    class: 'form-err', role: 'alert',
  });
  c.append(code, name, err);

  // Pick a colour for the seat - it rides every list your name appears in.
  let chosenColour = null;
  c.append(el('p', { class: 'welcome-fine' }, 'Your colour at the table, if you like'));
  const swatches = el('div', {
    class: 'swatch-row', role: 'group', 'aria-label': 'Seat colour',
  });
  for (const [i, colour] of SEAT_COLOURS.entries()) {
    const b = el('button', {
      'data-colour': colour,
      class: 'swatch', style: `background:${colour}`,
      'aria-label': `Seat colour: ${COLOUR_NAMES[i]}`,
      'aria-pressed': 'false',
      onClick: () => {
        chosenColour = chosenColour === colour ? null : colour;
        for (const s of swatches.children) {
          const on = s.dataset.colour === chosenColour;
          s.classList.toggle('picked', on);
          s.setAttribute('aria-pressed', String(on));
        }
      },
    });
    swatches.append(b);
  }
  c.append(swatches);

  const row = el('div', { class: 'btnrow join-go' });
  row.append(el('button', {
    class: 'act',
    onClick: async () => {
      err.textContent = '';
      const out = await session.join({
        code: code.value.trim(), name: name.value.trim() || 'Player',
      });
      if (!out.ok) {
        err.textContent = out.error || 'That did not work.';
        return;
      }
      if (chosenColour && out.profile?.id) {
        // Cosmetic, so best-effort: a failed recolour must not stop a join.
        try {
          await db.put('profiles', { ...out.profile, colour: chosenColour });
          await session.refresh();
        } catch { /* the seat still works uncoloured */ }
      }
      drawClaim(onDone);
    },
  }, 'Join'));
  row.append(el('button', {
    class: 'act ghost',
    onClick: () => { unmount(); onDone?.(); },
  }, 'Not now'));
  const mine = dmSeatButton({ before: unmount });
  if (mine) row.append(mine);
  c.append(row);
  c.append(el('p', { class: 'welcome-fine' },
    'You can watch without joining. A seat is what lets you play.'));
  // A deep link already answered the code question - the name is all
  // that is left to type.
  (prefillCode ? name : code).focus();
}

const takenBy = (id) => (session.current()?.profiles || [])
  .find((p) => (p.characterIds || []).includes(id))?.name || null;

function drawClaim(onDone, trouble = '') {
  const c = card();
  claiming = { onDone, asked: session.askedFor() };
  const me = session.me();
  c.append(...[logo(), scene('first', 'hero-door'), el('h2', {}, `Welcome, ${me?.name || 'traveller'}.`)].filter(Boolean));

  const status = session.current() || {};
  const claimed = new Set((status.profiles || [])
    .flatMap((p) => p.characterIds || []));
  const unclaimed = (getState().characters || [])
    .filter((ch) => !claimed.has(ch.id));

  if (trouble) c.append(el('p', { class: 'form-err', role: 'alert' }, trouble));
  if (unclaimed.length) {
    c.append(el('p', {}, 'Whose story is yours?'));
    // Eight at first: the rest of a long shelf is one tap away.
    let asking = false;
    const claim = async (ch) => {
      if (asking) return;
      asking = true;
      const out = await session.claim(ch.id);
      if (!out?.ok) {
        // Somebody was quicker, or the server said no. The claim has read the
        // table again, so the list drawn now is the one that is still free.
        const who = takenBy(ch.id);
        const heroes = await db.list('characters').catch(() => null);
        if (heroes) setState({ characters: heroes });
        if (overlay) {
          drawClaim(onDone, who ? `${who} has just taken ${ch.name || 'that hero'}. Pick another.`
            : out?.error || 'That did not work. Try again.');
        }
        return;
      }
      unmount();
      onDone?.(ch.id);
    };
    const words = (ch) => `Play as ${ch.name || 'Unnamed'}`;
    c.append(heroPicks(unclaimed.slice(0, 8), words, claim));
    if (unclaimed.length > 8) {
      c.append(el('details', { class: 'more' }, el('summary', {}, `${unclaimed.length - 8} more`),
        heroPicks(unclaimed.slice(8), words, claim)));
    }
  } else {
    c.append(el('p', { class: 'muted' },
      'No unclaimed characters are waiting.'));
  }
  const held = heldHeroes(() => { if (overlay && claiming) drawClaim(onDone); });
  if (held) c.append(held);

  const row = el('div', { class: 'btnrow join-go' });
  if (session.forgeOpen()) {
    row.append(el('button', {
      class: `act small${unclaimed.length ? ' ghost' : ''}`,
      onClick: () => { unmount(); onDone?.('new'); },
    }, 'Make a new character'));
  } else {
    c.append(el('p', { class: 'welcome-fine' },
      'The forge is closed, so new characters wait for the DM to open it.'));
  }
  // Open while the forge is closed: nothing is made before the DM says yes.
  row.append(el('button', { class: 'act ghost small', onClick: () => { unmount(); onDone?.('pdf'); } }, 'I have a PDF'));
  row.append(el('button', {
    class: 'act ghost small',
    onClick: () => { unmount(); onDone?.(); },
  }, 'Just watch'));
  c.append(row);
}
