/**
 * Asks a model where things stand in a scene (core/lay.js has the question and reads the answer). Always by a press, the
 * terms first. What comes back waits in page.layIdea until the DM has looked at it.
 */

import { toast } from '../../core/store.js';
import { generateText, lettersIn, onTerms } from '../../core/providers.js';
import { layAsk, readLay, saysHow } from '../../core/lay.js';
import { hold, madeBy, staysHere, whoDoes } from './screen-model.js';

export const JOB = 'dm_scene_lay';
export const TOKENS = 700;
const BAD = 'What it wrote could not be used. Try again, or set it yourself.';

let busy = false;
export const askingNow = () => busy;

/** The answer as it is kept with the page. Null when it is none. */
export function ideaFrom(got, asked, ms = 0) {
  const lay = readLay(got.text, asked);
  return lay && { ...lay, by: 'model', made: madeBy(got, ms, '') };
}
export const putIdea = (idea) => (page) => ({ ...page, layIdea: idea });

export async function askLay(page, map, { write, redraw }) {
  const open = layAsk(page, map);
  if (!open) return;
  const held = hold();
  if (!held) { toast('The model is still writing', 'warn'); return; }
  busy = true;
  redraw();
  try {
    const { system, prompt, asked } = open;
    const since = Date.now();
    const rung = staysHere() ? 'here' : undefined;
    const got = await onTerms(JOB, (agreed) => generateText({ capability: JOB, system, prompt, agreed, rung, form: 'lay', maxTokens: TOKENS, temperature: 0 }),
      { shown: whoDoes(JOB), rung, letters: lettersIn(system + prompt), words: 'the words of this scene, and the names of what stands in it' }).catch(() => ({ ok: false }));
    if (!got.ok) { toast(got.reason || 'The model did not answer.', 'bad'); return; }
    const idea = ideaFrom(got, asked, Date.now() - since);
    if (!idea) { toast(BAD, 'bad'); return; }
    await write(page, putIdea(idea));
    const n = saysHow(idea);
    toast(n ? `${n} to look over` : 'It found nothing more in the words of the scene.', n ? 'ok' : 'warn');
  } catch (err) { toast(err.message || String(err), 'bad'); } finally { held.free(); busy = false; redraw(); }
}
