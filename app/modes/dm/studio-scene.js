/**
 * "Seen and heard here": the picture, the narrator and the sounds of the scene
 * that is open, beside the work on the DM's Screen. They were made on Campaign
 * (studio.js). Only this computer plays them, and the picture stays the DM's
 * until it is shown from the World book.
 */

import { el, selfPainting } from '../../core/store.js';
import { db } from '../../core/db.js';
import { hasPicture, partsOf } from '../../core/pages.js';
import { inPieces, spoken } from '../../core/studio.js';
import { bare } from '../../core/checks.js';
import { aloudOf, openMade, soundsOf } from './made-here.js';
import { playLine, playingNow } from './lines.js';
import { bookLink } from './shared.js';
import { btn, fine, fold } from './screen-parts.js';

const row = (x, words) => {
  const on = playingNow() === x.id;
  return el('li', { class: `line-row${on ? ' is-on' : ''}` },
    btn(on ? 'Stop' : 'Play', () => playLine(x.id, x), { kind: on ? 'small' : 'ghost small', name: `${on ? 'Stop' : 'Play'}: ${words}`, keep: `studio:play:${x.id}`, pressed: on }), el('span', {}, words));
};

/** In the order of the book, and only what still says what stands there. */
function aloudHere(page) {
  const now = partsOf(page).filter((p) => p.as === 'read').flatMap((p) => inPieces(bare(p.text)));
  const have = aloudOf(page.id);
  return now.map((t) => have.find((x) => x.text === spoken(t))).filter(Boolean);
}

const pictures = new Map();      // a page's id and when it was saved -> its picture, or '' while it comes
function pictureOf(page, redraw) {
  if (!hasPicture(page)) return null;
  if (typeof page.picture === 'string') return page.picture;
  const key = `${page.id} ${page.picture.v || page.updatedAt || ''}`;
  if (!pictures.has(key)) {
    pictures.set(key, '');
    if (pictures.size > 12) pictures.delete(pictures.keys().next().value);
    db.picture(page.picture).then((src) => { pictures.set(key, src || ''); redraw(); }, () => {});
  }
  return pictures.get(key) || null;
}

/** The fold on the DM's side. With nothing made for the scene it is not there. */
export function sceneHeard(S) {
  const page = S.scene;
  if (!page || !S.campaign) return null;
  openMade(S.campaign.id);
  let host = null;
  const draw = () => {
    const aloud = aloudHere(page);
    const sounds = soundsOf(page.id);
    const src = pictureOf(page, () => host?.paint?.());
    const any = aloud.length || sounds.length || src;
    return any ? [fold('studio-scene', 'Seen and heard here', [
      src ? el('figure', { class: 'studio-seen' }, el('img', { src, alt: `Picture of ${page.name || 'the scene'}`, width: '256', height: '256' }),
        el('figcaption', { class: 'muted fine' }, 'To show it to the players: ', bookLink('pages', page.id, 'its page in the World book'))) : null,
      aloud.length ? el('ul', { class: 'line-list', 'aria-label': 'Read aloud' }, aloud.map((x) => row(x, x.text.length > 120 ? `${x.text.slice(0, 117)}...` : x.text))) : null,
      sounds.length ? el('ul', { class: 'line-list', 'aria-label': 'Sounds of the scene' }, sounds.map((x) => row(x, `${x.name}${x.loop ? ' (goes on until you stop it)' : ''}`))) : null,
      fine('Only this computer plays them.')])] : [];
  };
  host = selfPainting('data-studio-scene', draw, { class: 'studio-scene' });
  // It hears when a line begins and ends, as the lines do.
  host.setAttribute('data-lines', '');
  return host;
}
