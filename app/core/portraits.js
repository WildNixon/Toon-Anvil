/**
 * A face for somebody the party met.
 *
 * Drawn on the DM's own machine, or by the paid service the DM chose for this
 * job in Settings, then made small before it is kept: a full-size picture is
 * half a megabyte or more, and it would travel with the list of people to every
 * phone on every change.
 */

import { generateImage, onTerms } from './providers.js';

const EDGE = 256;

/** The middle of a picture as a square, no bigger than `edge`. */
export function squared(src, edge = EDGE) { return shrink(src, edge); }

function shrink(src, edge = EDGE) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const side = Math.min(img.naturalWidth, img.naturalHeight);
      const canvas = document.createElement('canvas');
      const out = edge === EDGE ? EDGE : Math.min(edge, side);      // a large one is not blown up
      canvas.width = out; canvas.height = out;
      canvas.getContext('2d').drawImage(img,
        (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side,
        0, 0, out, out);
      resolve(canvas.toDataURL('image/jpeg', 0.82));
    };
    img.onerror = () => reject(new Error('what came back is not a picture'));
    img.src = src;
  });
}

/** What came back, no bigger than it has to be. Pixel art is small already and stays as it is. */
async function small(src) {
  const img = new Image();
  img.src = src;
  await img.decode();
  return img.naturalWidth <= EDGE && img.naturalHeight <= EDGE && src.length < 200000 ? src : shrink(src);
}

/** A picture for another job than a face. The DM always reads the words first. { ok, image } or { ok, reason }. */
export async function drawFor(job, prompt, { full = false } = {}) {
  const r = await onTerms(job, (agreed) => generateImage({ capability: job, prompt, agreed }), { words: prompt, always: true });
  if (!r.ok) return r;
  try { return { ok: true, image: full ? r.image : await small(r.image) }; } catch { return { ok: false, reason: 'What came back is not a picture.' }; }
}

const running = new Map();   // the words -> the picture on its way: asked for twice is still one

/**
 * `about` is a few plain phrases. Resolves { ok, portrait } or { ok, reason }.
 *
 * A name and a place on a person's page are the DM's own words. Before they
 * leave for a paid service the DM reads exactly what goes, to whom and for how
 * much. `rolled` says they came off the app's own tables; then the terms `shown`
 * beside the button are enough, while they still hold. `look` is how it should look, in words
 * of the app's own (lookWords() in book-voice.js): it stands beside the button too.
 */
export function drawPortrait(name, about = [], { rolled = false, shown = null, look = '' } = {}) {
  const prompt = `Fantasy character portrait, head and shoulders, painted. ${name}. ${about.filter(Boolean).join('. ')}`.trim().replace(/([^.!?])$/, look ? '$1.' : '$1') + (look ? ` ${look}` : '');
  if (!running.has(prompt)) running.set(prompt, draw(prompt, rolled, shown).finally(() => running.delete(prompt)));
  return running.get(prompt);
}

async function draw(prompt, rolled, shown) {
  const r = await onTerms('npc_portrait', (agreed) => generateImage({ capability: 'npc_portrait', prompt, agreed }),
    { shown, words: prompt, always: !rolled });
  if (!r.ok) return r;
  try {
    return { ok: true, portrait: await shrink(r.image) };
  } catch (err) { return { ok: false, reason: err.message }; }
}
