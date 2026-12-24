/**
 * A face for somebody the party met.
 *
 * Drawn on the DM's own machine, or by the paid service the DM chose for this
 * job in Settings, then made small before it is kept: a full-size picture is
 * half a megabyte or more, and it would travel with the list of people to every
 * phone on every change.
 */

import { capabilities, generateImage, inCents } from './providers.js';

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

/** The paid service that draws portraits: { service, model, name, cents }, or null for this computer. */
export async function paidPainter() {
  const c = (await capabilities()).jobs?.npc_portrait;
  return c && c.service !== 'sd-local' ? c : null;
}

const running = new Map();   // the words -> the picture on its way: asked for twice is still one

/**
 * `about` is a few plain phrases. Resolves { ok, portrait } or { ok, reason }.
 *
 * A name and a place on a person's page are the DM's own words. Before they
 * leave for a paid service the DM reads exactly what goes, to whom and for how
 * much. `rolled` says they came off the app's own tables.
 */
export function drawPortrait(name, about = [], { rolled = false } = {}) {
  const prompt = `Fantasy character portrait, head and shoulders, painted. ${name}. ${about.filter(Boolean).join('. ')}`.trim();
  if (!running.has(prompt)) running.set(prompt, draw(prompt, rolled).finally(() => running.delete(prompt)));
  return running.get(prompt);
}

async function draw(prompt, rolled) {
  const paid = await paidPainter();
  if (paid && !rolled) {
    const who = (await capabilities()).providers?.[paid.service]?.label || paid.service;
    if (!window.confirm(`These words go to ${who}:\n\n${prompt}\n\nOne picture, ${inCents(paid.cents)}. Send them?`)) {
      return { ok: false, reason: 'Nothing was sent.' };
    }
  }
  const r = await generateImage({ capability: 'npc_portrait', prompt });
  if (!r.ok) return r;
  try {
    return { ok: true, portrait: await shrink(r.image) };
  } catch (err) { return { ok: false, reason: err.message }; }
}
