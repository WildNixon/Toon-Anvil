/**
 * One subclass against its sibling, for "Balance all": the measure and the
 * search that "Measure + auto-balance" does, with neither the worth of each
 * feature nor the play guide, which nobody reads 180 of.
 *
 * It asks nothing of the screen, so it runs in a worker as well as on the page.
 */

import { compendia, dataFile } from '../core/db.js';
import { HOW, HOW_WRITTEN, idleIn, OTHER, runsBehind, tune } from './tune.js';
import { measureOwn } from './across.js';
import { byOf, idOf, isWritten, markOf, markOfBy, WRITTEN } from './measured.js';
import { withClass } from './ownhero.js';

let rules = null;
/** What every fight is played with. Read once by whoever asks. */
export async function load() {
  const [c, srdEffects, spellsDo] = await Promise.all([
    compendia('classes', 'species', 'backgrounds', 'feats', 'equipment', 'monsters', 'spells'),
    dataFile('srd-effects.json'), dataFile('spell-mechanics.json'),
  ]);
  const { monsters, spells, ...sources } = c;
  return { sources: { ...sources, srdEffects }, monsters, spells, mechanics: spellsDo.mechanics };
}

/** By its id it is the one in the data file; the DM's own comes whole. */
export async function theCampaign(campaign) {
  if (typeof campaign !== 'string') return campaign;
  const file = await dataFile('test-campaign.json');
  if (idOf(file) !== campaign) throw new Error(`There is no test campaign "${campaign}" here.`);
  return file;
}

/**
 * `brew` has its effects (acceptSuggestions). `sibling` is what an earlier
 * answer gave back for this class, so that it is measured once. In the answer
 * `left` is what no fight weighs in it, and `by` which campaign and which measure
 * it came from. `own` is
 * { cls, subs } for one of a class of the user's own: that class, and all of
 * its subclasses as they are written.
 *
 * `campaign` is the id of the written campaign, or one that owncampaign.js made;
 * without it the first is played. Such an answer says in `band` how far off is
 * still level, and in `idle` which features, by their place, changed nothing in any fight. An answer of one campaign is no `sibling` for another: such a one
 * says in its own `by` where it was measured (the level of a class of the user's
 * own in its `mark`), and is refused anywhere else.
 *
 * One of a class of the user's own goes by the first campaign or by the written
 * one. The bands between classes are made for no other, so a campaign of the
 * DM's own is refused for it.
 */
export async function judge(brew, { sibling = null, pause = null, own = null, campaign = null } = {}) {
  rules ||= load().catch((err) => { rules = null; throw err; });
  const { sources, ...rest } = await rules;
  if (own && isWritten(campaign) && idOf(campaign) !== WRITTEN) throw new Error('A subclass of a class of your own is not measured in a campaign of your own: the bands between classes are not worked out for it.');
  const played = isWritten(campaign) ? await theCampaign(campaign) : null;
  if (own) return judgeOwn(brew, own, { sources, ...rest }, sibling, pause, played);
  // The first campaign's says nothing, as ever. Two of the DM's own have the same measures, so tune() could not tell them apart.
  if (sibling && markOfBy(sibling.by) !== markOf(played)) throw new Error(OTHER);
  const got = await tune({ ...(played ? { ...HOW_WRITTEN, campaign: played } : HOW), ...rest, brew, sources: { ...sources, homebrew: [brew] }, pause,
    measured: sibling ? { sibling: sibling.a, siblingB: sibling.b, siblingC: sibling.c } : null });
  const cls = sources.classes.find((c) => c.id === got.classId);
  const idle = played ? await idleIn({ ...rest, brew, runs: runsBehind(got), sources, campaign: played, pause }) : [];
  return {
    against: cls?.subclasses?.find((s) => s.id === got.siblingId)?.name || got.siblingId,
    before: got.baselineScore.composite, after: got.finalScore.composite, axes: got.finalScore.axes, check: got.check,
    left: got.left, by: got.by, ...(idle.length ? { idle } : {}), ...(played ? { band: got.band } : {}),
    applied: got.applied.map(({ knob, from, to, at }) => ({ knob, from, to, at })),
    sibling: { a: got.sibling, b: got.siblingB, c: got.siblingC, ...(played ? { by: got.by } : {}) },
  };
}

/**
 * The rules have no sibling for it: it is measured by the level of its own
 * class, beside the closest standard one (across.js). `own` in the answer is
 * what is said of it: { judged, hold, line, why, parts, notJudged }. What no
 * fight can play as itself has no number at all.
 */
async function judgeOwn(brew, own, { sources, ...rest }, level, pause, played) {
  const how = played ? { ...HOW_WRITTEN, campaign: played } : HOW;
  const got = await measureOwn({ ...own, ...rest, sources, sub: brew, seeds: how.seeds, pause, level, campaign: played });
  const { judged } = got.judging;
  const said = { judged, hold: got.itself?.hold || null, ...got.words };
  const answer = { against: `the level of ${own.cls.name}`, before: got.itself?.composite ?? null, after: got.itself?.composite ?? null,
    axes: got.itself?.axes || null, check: null, applied: [], own: said, left: got.itself?.left || [], by: byOf(played),
    ...(played ? { band: how.band } : {}), sibling: got.level };
  if (!got.tune) return answer;
  const t = await tune({ ...how, ...rest, ...got.tune, brew, pause, sources: { ...withClass(sources, own.cls), homebrew: [brew] } });
  return { ...answer, after: t.finalScore.composite, axes: t.finalScore.axes, check: t.check,
    applied: t.applied.map(({ knob, from, to, at }) => ({ knob, from, to, at })),
    sibling: { ...got.level, c: t.siblingC || got.level.c || null } };
}
