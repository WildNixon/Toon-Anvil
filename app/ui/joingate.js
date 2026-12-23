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

import { getState, el } from '../core/store.js';
import { db } from '../core/db.js';
import * as session from '../core/session.js';
import { heroPicks } from './welcome.js';

// Six seat colours, distinct at a glance across both themes. Cosmetic
// identity is play: the colour follows this seat onto rail rows, runner
// rows and party vitals on every screen at the table.
export const SEAT_COLOURS = [
  '#b84a16', '#2f5d50', '#5b3a8e', '#1f6f8b', '#8a6a24', '#a03a5e',
];

const COLOUR_NAMES = ['orange', 'green', 'purple', 'blue', 'gold', 'rose'];

let overlay = null;

export function mounted() { return Boolean(overlay); }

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
}

/* ------------------------------------------------------------------ */

function card() {
  const c = el('div', { class: 'welcome-card', role: 'document' });
  overlay.innerHTML = '';
  overlay.append(c);
  return c;
}

function drawJoin(onDone, prefillCode = null) {
  const c = card();
  c.append(el('h2', {}, 'A table is open.'));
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
  c.append(row);
  c.append(el('p', { class: 'welcome-fine' },
    'You can watch without joining. A seat is what lets you play.'));
  // A deep link already answered the code question - the name is all
  // that is left to type.
  (prefillCode ? name : code).focus();
}

function drawClaim(onDone) {
  const c = card();
  const me = session.me();
  c.append(el('h2', {}, `Welcome, ${me?.name || 'traveller'}.`));

  const status = session.current() || {};
  const claimed = new Set((status.profiles || [])
    .flatMap((p) => p.characterIds || []));
  const unclaimed = (getState().characters || [])
    .filter((ch) => !claimed.has(ch.id));

  if (unclaimed.length) {
    c.append(el('p', {}, 'Whose story is yours?'));
    // Eight at first: the rest of a long shelf is one tap away.
    const claim = async (ch) => {
      await session.claim(ch.id);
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
  row.append(el('button', {
    class: 'act ghost small',
    onClick: () => { unmount(); onDone?.(); },
  }, 'Just watch'));
  c.append(row);
}
