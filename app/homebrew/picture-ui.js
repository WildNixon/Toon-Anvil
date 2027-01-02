/**
 * A picture for a piece of homebrew: a subclass, a class, a species or
 * a background. A feat has no card where it could be seen. The DM writes what is to be seen, the picture is shown
 * to the DM first, and only one that is kept goes into the record, where the
 * players' cards find it (ownPicture() in ui/art.js).
 *
 * Its rules and its text are never sent: only its name, what kind of thing it
 * is, and the words typed here.
 */

import { drawFor } from '../core/portraits.js';
import { capabilities, costWords, dealFor, dealName, goesOut } from '../core/providers.js';
import { classNamed, el, toast } from '../core/store.js';
import { ownPicture } from '../ui/art.js';
import { go } from '../app.js';

export const JOB = 'homebrew_picture';

let at = null;       // { id, words, busy, got } of the one that is open
let deal;            // who draws; undefined until it is known, null for nobody
// Without a choice it is the program on this computer, and that one may not be running.
const whoDraws = (caps) => { const d = dealFor(caps, JOB); return d && caps.providers?.[d.service]?.configured !== false ? d : null; };

const line = (text) => String(text || '').replace(/\s+/g, ' ').trim();
/** All that is sent. */
export function pictureWords(b, said = '') {
  const name = line(b.name || b.id);
  const what = {
    class: `Fantasy character art, one figure, painted. An adventurer of the class ${name}.`,
    species: `Fantasy character art, one figure, painted. One of the people called ${name}.`,
    background: `Fantasy character art, one figure, painted. Somebody whose life before adventuring was: ${name}.`,
  }[b.kind] || `Fantasy character art, one figure, painted. ${b.class ? `A ${classNamed(b.class)} of the subclass` : 'An adventurer of the subclass'} ${name}.`;
  const more = line(said);
  return more ? `${what} ${more}${/[.!?]$/.test(more) ? '' : '.'}` : what;
}

export function pictureButton(b, redraw) {
  if (b.kind === 'feat') return null;
  const open = at?.id === b.id;
  return el('button', { class: 'act ghost small', 'aria-label': `Picture of ${b.name}`, 'aria-expanded': String(open), disabled: Boolean(b._error) || Boolean(at?.busy),
    onClick: () => {
      at = open ? null : { id: b.id, words: '', busy: false, got: null };
      redraw();
      // Asked anew each time: the choice may have been made in Settings a moment ago.
      if (at) capabilities({ refresh: true }).then((caps) => { deal = whoDraws(caps); if (at) redraw(); });
    } }, 'Picture');
}

/** `keep(picture)` saves it on the record, null takes it off. It answers whether that worked. */
export function pictureBox(b, { redraw, keep }) {
  if (at?.id !== b.id) return null;
  const mine = at;
  const save = async (picture, word) => {
    mine.busy = true;
    redraw();
    const done = await keep(picture);
    mine.busy = false;
    if (done) { mine.got = null; toast(word, 'ok'); }
    redraw();
  };
  const draw = async () => {
    mine.busy = true;
    redraw();
    const r = await drawFor(JOB, pictureWords(b, mine.words)).catch((err) => ({ ok: false, reason: err.message }));
    mine.busy = false;
    if (r.ok) mine.got = r.image; else toast(r.reason || 'No picture came', 'bad');
    redraw();
  };
  const now = ownPicture(b, 128);
  const box = el('div', { class: 'hb-picture', role: 'group', 'aria-label': `Picture for ${b.name}` });
  if (now) box.append(el('figure', {}, now, el('figcaption', {}, 'What players see now')));
  if (mine.got) box.append(el('figure', {}, ownPicture({ name: b.name, picture: mine.got }, 128), el('figcaption', {}, 'The new one. Only you see it yet.')));
  if (deal === null) {
    box.append(el('p', {}, 'Nobody can draw here yet. Stable Diffusion on this computer does it for free, once it is running. Or add a key for a service in Settings and choose it for this.'),
      el('div', { class: 'btnrow' }, el('button', { class: 'act small', onClick: () => go('settings/keys') }, 'Open Settings')));
  } else {
    box.append(el('label', { class: 'field' }, 'What should it show? You can leave this empty.',
      el('input', { type: 'text', maxlength: '300', value: mine.words, disabled: mine.busy, 'data-keep': `picture:${b.id}`, placeholder: 'e.g. a knight whose sword burns, in the snow', onInput: (e) => { mine.words = e.target.value; } })),
    deal ? el('p', { class: 'muted fine' }, goesOut(deal) ? `Drawn by ${dealName(deal)}. ${costWords(deal)} You read the words before they go. Its rules and text stay here.` : 'Drawn on this computer. Nothing is sent and it is free.') : null,
    el('div', { class: 'btnrow' },
      el('button', { class: 'act small', disabled: mine.busy || !deal, 'data-keep': `picture:draw:${b.id}`, onClick: draw }, mine.busy ? 'Working...' : mine.got || now ? 'Draw another' : 'Draw a picture'),
      mine.got ? el('button', { class: 'act small', disabled: mine.busy, onClick: () => save(mine.got, `${b.name} has its picture. Players see it in Build.`) }, 'Keep it') : null,
      mine.got ? el('button', { class: 'act ghost small', disabled: mine.busy, onClick: () => { mine.got = null; redraw(); } }, 'Throw it away') : null));
  }
  if (now) box.append(el('div', { class: 'btnrow' }, el('button', { class: 'act ghost small', disabled: mine.busy, onClick: () => save(null, 'The picture is gone.') }, 'Remove the picture')));
  return box;
}
