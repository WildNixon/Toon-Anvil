/**
 * The score of a talk beside the score of the fights: asked for by the list of
 * "Balance all" and by the bench, worked out one after another on the page, and
 * remembered for as long as the app is open. sim/social-worth.js measures.
 *
 * It says something and offers nothing: no number is ever changed for it, and
 * no answer of the fights is read or written here.
 */

import { compendia, dataFile } from '../core/db.js';
import { talkWords } from '../core/scenes.js';
import { el } from '../core/store.js';
import { acceptSuggestions } from './mapping.js';
import { keyOf } from './balance.js';

/** At an open table the server gives the words of a talk to the DM's seat alone. */
const NO_WORDS = 'In talks: not measured. This device was not given the rules of a talk. At an open table only the DM has them.';
const breath = () => new Promise((go) => { setTimeout(go, 0); });

let known = null;
async function load() {
  const [rules, sources, srdEffects, campaign, { SIBLING }, worth] = await Promise.all([
    talkWords(), compendia('classes', 'species', 'backgrounds', 'feats', 'equipment'), dataFile('srd-effects.json'),
    dataFile('test-campaign.json'), import('../sim/tune.js'), import('../sim/social-worth.js')]);
  return { rules, sources: { ...sources, srdEffects }, grows: campaign.hero, SIBLING, ...worth };
}

/** { size, words, more, warn } of social-worth.js, or null for one that no class can play. */
export async function talkScore(brew, own = null) {
  if (!brew?.class || (brew.kind || 'subclass') !== 'subclass') return null;
  known ||= load().catch((err) => { known = null; throw err; });
  const { rules, sources, grows, SIBLING, socialWorth, worthWords } = await known;
  if (!rules) { known = null; return { size: 'none', words: NO_WORDS, more: null, warn: false }; }
  const classId = String(brew.class).toLowerCase();
  if (!own && !SIBLING[classId]) return null;
  return worthWords(await socialWorth({ ...acceptSuggestions(brew), class: own?.cls.id || classId },
    { sources, own: own?.cls || null, sibling: own ? null : SIBLING[classId], grows, rules, pause: breath }));
}

/** The lines of a score, for a row or for the bench. */
export function talkLines(score) {
  if (!score) return [];
  const { words, more, warn, size } = score;
  return [el('p', { class: `hb-talk fine${warn ? ' is-warn' : size === 'none' ? ' muted' : ''}` }, words, more ? el('span', { class: 'muted' }, ` At ${more}.`) : null)];
}

const scores = new Map();     // key -> the score, or null
const asked = new Map();      // key -> [brew, own], those that wait
let working = false;

async function work(ready) {
  if (working) return;
  working = true;
  let told = Date.now();
  while (asked.size) {
    const [[key, [brew, own]]] = asked;
    let score = null;
    try {
      // eslint-disable-next-line no-await-in-loop
      score = await talkScore(brew, own);
    } catch (err) { score = { size: 'none', words: `In talks: the measure broke off: ${err.message}`, more: null, warn: false }; }
    scores.set(key, score);
    asked.delete(key);
    // A long list is not drawn anew for every line of it.
    if (!asked.size || Date.now() - told > 1000) { ready(); told = Date.now(); }
    // eslint-disable-next-line no-await-in-loop
    await breath();
  }
  working = false;
}

/** The lines for a thing of the list as far as they are known. What is not yet is worked out, and `ready` is called when there is more to show. */
export function linesFor({ brew, own }, ready) {
  if (!brew?.features) return [];
  const key = `${keyOf(brew)}-${own?.mark || ''}`;
  if (scores.has(key)) return talkLines(scores.get(key));
  if (!asked.has(key)) { asked.set(key, [brew, own]); setTimeout(work, 0, ready); }
  return [];
}
