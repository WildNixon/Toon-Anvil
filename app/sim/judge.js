/**
 * One subclass against its sibling, for "Balance all": the measure and the
 * search that "Measure + auto-balance" does, with neither the worth of each
 * feature nor the play guide, which nobody reads 180 of.
 *
 * It asks nothing of the screen, so it runs in a worker as well as on the page.
 */

import { compendia, dataFile } from '../core/db.js';
import { HOW, tune } from './tune.js';

let rules = null;
async function load() {
  const [c, srdEffects, spellsDo] = await Promise.all([
    compendia('classes', 'species', 'backgrounds', 'feats', 'equipment', 'monsters', 'spells'),
    dataFile('srd-effects.json'), dataFile('spell-mechanics.json'),
  ]);
  const { monsters, spells, ...sources } = c;
  return { sources: { ...sources, srdEffects }, monsters, spells, mechanics: spellsDo.mechanics };
}

/**
 * `brew` has its effects (acceptSuggestions). `sibling` is what an earlier
 * answer gave back for this class, so that it is measured once.
 */
export async function judge(brew, { sibling = null, pause = null } = {}) {
  rules ||= load().catch((err) => { rules = null; throw err; });
  const { sources, ...rest } = await rules;
  const got = await tune({ ...HOW, ...rest, brew, sources: { ...sources, homebrew: [brew] }, pause,
    measured: sibling ? { sibling: sibling.a, siblingB: sibling.b, siblingC: sibling.c } : null });
  const cls = sources.classes.find((c) => c.id === got.classId);
  return {
    against: cls?.subclasses?.find((s) => s.id === got.siblingId)?.name || got.siblingId,
    before: got.baselineScore.composite, after: got.finalScore.composite, axes: got.finalScore.axes, check: got.check,
    applied: got.applied.map(({ knob, from, to, at }) => ({ knob, from, to, at })),
    sibling: { a: got.sibling, b: got.siblingB, c: got.siblingC },
  };
}
