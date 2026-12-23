/**
 * A face for somebody the party met.
 *
 * Drawn by the picture service on the DM's own machine, then made small before
 * it is kept: a full-size picture is half a megabyte, and it would travel with
 * the list of people to every phone on every change.
 */

import { generateImage } from './providers.js';

const EDGE = 256;

function shrink(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const side = Math.min(img.naturalWidth, img.naturalHeight);
      const canvas = document.createElement('canvas');
      canvas.width = EDGE; canvas.height = EDGE;
      canvas.getContext('2d').drawImage(img,
        (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side,
        0, 0, EDGE, EDGE);
      resolve(canvas.toDataURL('image/jpeg', 0.82));
    };
    img.onerror = () => reject(new Error('what came back is not a picture'));
    img.src = src;
  });
}

/** `about` is a few plain phrases. Resolves { ok, portrait } or { ok, reason }. */
export async function drawPortrait(name, about = []) {
  const r = await generateImage({
    capability: 'npc_portrait',
    prompt: `Fantasy character portrait, head and shoulders, painted. ${name}. `
      + about.filter(Boolean).join('. '),
  });
  if (!r.ok) return r;
  try {
    return { ok: true, portrait: await shrink(r.image) };
  } catch (err) { return { ok: false, reason: err.message }; }
}
