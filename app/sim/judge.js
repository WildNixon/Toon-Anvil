/**
 * One subclass against its sibling, for "Balance all": the measure and the
 * search that "Measure + auto-balance" does, with neither the worth of each
 * feature nor the play guide, which nobody reads 180 of.
 *
 * It asks nothing of the screen, so it runs in a worker as well as on the page.
 */

import { compendia, dataFile } from '../core/db.js';
import { HOW, tune } from './tune.js';
import { measureOwn } from './across.js';
import { MEASURED_BY } from './measured.js';
import { withClass } from './ownhero.js';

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
 * answer gave back for this class, so that it is measured once. In the answer
 * `left` is what no fight weighs in it, and `by` which campaign and which measure
 * it came from. `own` is
 * { cls, subs } for one of a class of the user's own: that class, and all of
 * its subclasses as they are written.
 */
export async function judge(brew, { sibling = null, pause = null, own = null } = {}) {
  rules ||= load().catch((err) => { rules = null; throw err; });
  const { sources, ...rest } = await rules;
  if (own) return judgeOwn(brew, own, { sources, ...rest }, sibling, pause);
  const got = await tune({ ...HOW, ...rest, brew, sources: { ...sources, homebrew: [brew] }, pause,
    measured: sibling ? { sibling: sibling.a, siblingB: sibling.b, siblingC: sibling.c } : null });
  const cls = sources.classes.find((c) => c.id === got.classId);
  return {
    against: cls?.subclasses?.find((s) => s.id === got.siblingId)?.name || got.siblingId,
    before: got.baselineScore.composite, after: got.finalScore.composite, axes: got.finalScore.axes, check: got.check,
    left: got.left, by: got.by,
    applied: got.applied.map(({ knob, from, to, at }) => ({ knob, from, to, at })),
    sibling: { a: got.sibling, b: got.siblingB, c: got.siblingC },
  };
}

/**
 * The rules have no sibling for it: it is measured by the level of its own
 * class, beside the closest standard one (across.js). `own` in the answer is
 * what is said of it: { judged, hold, line, why, parts, notJudged }. What no
 * fight can play as itself has no number at all.
 */
async function judgeOwn(brew, own, { sources, ...rest }, level, pause) {
  const got = await measureOwn({ ...own, ...rest, sources, sub: brew, seeds: HOW.seeds, pause, level });
  const { judged } = got.judging;
  const said = { judged, hold: got.itself?.hold || null, ...got.words };
  const answer = { against: `the level of ${own.cls.name}`, before: got.itself?.composite ?? null, after: got.itself?.composite ?? null,
    axes: got.itself?.axes || null, check: null, applied: [], own: said, left: got.itself?.left || [], by: MEASURED_BY, sibling: got.level };
  if (!got.tune) return answer;
  const t = await tune({ ...HOW, ...rest, ...got.tune, brew, pause, sources: { ...withClass(sources, own.cls), homebrew: [brew] } });
  return { ...answer, after: t.finalScore.composite, axes: t.finalScore.axes, check: t.check,
    applied: t.applied.map(({ knob, from, to, at }) => ({ knob, from, to, at })),
    sibling: { ...got.level, c: t.siblingC || got.level.c || null } };
}
