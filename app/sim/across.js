/**
 * A subclass of a class of your own, measured.
 *
 * It has no bundled sibling, so there are two questions, and one number for
 * both would be wrong:
 *
 *   whole     the hero against the closest standard hero, its SRD subclass on
 *             it. What the table feels.
 *   itself    this subclass against the level of its own class. What a
 *             subclass is balanced by.
 *
 * The auto-balance aims at the second and never at the first. A class that is
 * weaker than a Wizard makes all of its subclasses weaker than an Evoker, and
 * tuning each of them up would hide the fault of the class in five places, and
 * break them all on the day the class is mended. The class's own part is said
 * beside it, for a person to mend in the class.
 *
 * The level of the class is the mean of its subclasses as they are written,
 * when two or more can be measured: the hero as it is really played, and right
 * too for a class that gets its first power from the subclass. With one it is
 * the class with no subclass, and on top of it what the SRD subclass adds to
 * the closest class.
 *
 * What the simulator cannot play is "not judged": no word of weak or strong,
 * and no number is changed for it.
 */

import { runCampaign } from './campaign.js';
import { closestClass, FAR } from './closest.js';
import { notJudged, shows, withClass } from './ownhero.js';
import { score, SIBLING } from './tune.js';

/** The same as between two subclasses of one class: that is what is compared. */
export const SUBCLASS_BAND = 0.10;
/**
 * Between two classes 10 % says nothing. The twelve SRD heroes by this measure,
 * 24 campaigns each: of the 66 pairs 5 lie within 10 %. Half lie within 65 %,
 * four in five within 132 %, and the furthest are 232 % apart. A standard class
 * and the one closest to it, by closest.js: 1 to 38 %, the Monk aside, whose
 * blows count as control on every turn (170 % and more from all of its likes).
 */
export const CLASS_BAND = 0.40;
/** For a class that is like none of them, or like the Monk: four pairs in five. */
export const ANY_BAND = 1.35;

const KEYS = ['stDpr', 'dpr', 'wipeRate', 'cpa', 'downRate'];
const each = (fn) => Object.fromEntries(KEYS.map((k) => [k, fn(k)]));
const average = (list) => each((k) => list.reduce((n, m) => n + m[k], 0) / list.length);

async function measure(cfg, seeds, pause) {
  const runs = [];
  for (const seed of seeds) {
    runs.push(runCampaign({ ...cfg, seed }).metrics);
    // eslint-disable-next-line no-await-in-loop
    if (pause) await pause();
  }
  return average(runs);
}

/** A bundled class or subclass with its rules on it, as a homebrew one has them. */
const ruled = (thing, id, srdEffects) => ({ ...thing, custom: false,
  features: (thing.features || []).map((f) => ({ ...f, effects: f.effects?.length ? f.effects : srdEffects?.[id]?.[f.name] || [] })) });

/** Has a fight anything to see of this subclass? */
const measurable = (sub, book) => (sub.features || []).some((f) => (f.effects || []).some((e) => shows(e, book)));

/** The closest standard class, and the hero of it to stand beside. */
function besideOf(cls, sources) {
  const closest = closestClass(cls, sources.classes.filter((c) => SIBLING[c.id]));
  const its = sources.classes.find((c) => c.id === closest.id);
  const subclassId = SIBLING[closest.id];
  return { closest, against: { classId: closest.id, subclassId,
    name: `${its.name} (${its.subclasses.find((s) => s.id === subclassId)?.name || subclassId})` } };
}

const seedsFrom = (from, n) => Array.from({ length: n }, (_, i) => from + i);

/**
 * What of a hero is in the measure, and whether that is enough to call it weak
 * or strong. It is not when its magic cannot be cast, when a pool of its class
 * is spent on nothing, when a quarter of its features are for others, when more
 * than half are only words so far, or when less of it is seen than of the
 * standard hero beside it. A hero with 12 of 15 features missing measured
 * 81 % weaker than a Wizard, and that was the 12.
 */
export function judging(cls, sub, closestId, book) {
  const mine = notJudged(cls, sub, book);
  const its = book.sources.classes.find((c) => c.id === closestId);
  const theirSub = (its.subclasses || []).find((s) => s.id === SIBLING[closestId]);
  const theirs = notJudged(ruled(its, closestId, book.sources.srdEffects), theirSub && ruled(theirSub, closestId, book.sources.srdEffects), book);
  const ofClass = new Set((cls.features || []).map((f) => f.name));
  const why = [];
  if (mine.magic === false) why.push('magic');
  if (mine.parts.some((p) => p.why === 'pool' && ofClass.has(p.name))) why.push('pool');
  if (mine.parts.filter((p) => p.why === 'others').length * 4 >= mine.all) why.push('others');
  if (mine.parts.filter((p) => p.why === 'words').length * 2 > mine.all || mine.share > theirs.share) why.push('little');
  return { judged: !why.length, why, share: mine.share, theirShare: theirs.share, all: mine.all, seen: mine.seen, parts: mine.parts, words: mine.words };
}

/** The level of a class at one set of seeds: { theirs, level, mine: { subclass id: metrics } }. */
async function levelAt(from, by, { cls, subs, sources, monsters, spells, mechanics, seeds = 6, maxLevel = 20, pause = null }, against) {
  const all = withClass(sources, cls);
  const run = (classId, subclassId, homebrew = []) => measure({ monsters, spells, mechanics, maxLevel,
    sources: { ...all, homebrew }, classId, subclassId }, seedsFrom(from, seeds), pause);
  const theirs = await run(against.classId, against.subclassId);
  const mine = {};
  if (by.length > 1) {
    // eslint-disable-next-line no-await-in-loop
    for (const s of subs.filter((x) => by.includes(x.id))) mine[s.id] = await run(cls.id, s.id, [s]);
    return { theirs, mine, level: average(Object.values(mine)) };
  }
  const own = await run(cls.id, null);
  const bare = await run(against.classId, null);
  return { theirs, mine, level: each((k) => Math.max(0, own[k] + theirs[k] - bare[k])) };
}

/**
 * One subclass of a class of your own.
 *
 * @param {object} cfg { cls, sub, subs, sources, monsters, spells, mechanics,
 *                       seeds, maxLevel, pause, level }
 *   `sub` and `subs` have their effects (acceptSuggestions). `subs` are ALL the
 *   subclasses of the class, as they are written: its level does not move while
 *   they are tuned. `level` is what an earlier answer gave back for this class,
 *   so that it is measured once. It is plain data, for a worker and back.
 * @returns {{ closest, against, judging, level, mine, whole, class, itself, tune, words }}
 *   whole, class, itself   { composite, axes, band, verdict }, verdict 'level',
 *                          'weak' or 'strong'; null when it is not judged
 *   tune   { against, measured }: spread it into what tune() is given, with
 *          `sources` from withClass(), and the subclass is balanced by the
 *          level of its class. Null when there is nothing to tune
 */
export async function measureOwn(cfg) {
  const { cls, sub, subs = [sub], sources, monsters, spells, mechanics, seeds = 6, maxLevel = 20, pause = null } = cfg;
  const book = { sources, spells, mechanics };
  const { closest, against } = besideOf(cls, sources);
  const sees = judging(cls, sub, closest.id, book);
  const told = { closest, against, judging: sees };
  // No campaign is played for a hero the simulator cannot play as itself.
  if (!sees.judged) {
    const nothing = { ...told, level: cfg.level || null, mine: null, whole: null, class: null, itself: null, tune: null };
    return { ...nothing, words: wordsFor(cls, nothing) };
  }
  let { level } = cfg;
  if (!level) {
    const by = subs.filter((s) => measurable(s, book) && judging(cls, s, closest.id, book).judged).map((s) => s.id);
    const first = await levelAt(0, by, cfg, against);
    level = { by, a: first.level, b: null, theirs: first.theirs, mine: first.mine };
  }
  const mine = level.mine[sub.id] || await measure({ monsters, spells, mechanics, maxLevel,
    sources: { ...withClass(sources, cls), homebrew: [sub] }, classId: cls.id, subclassId: sub.id }, seedsFrom(0, seeds), pause);
  const band = closest.like < FAR || closest.id === 'monk' ? ANY_BAND : CLASS_BAND;
  const part = (m, to, within) => {
    const { axes, composite } = score(m, to);
    return { axes, composite, band: within, verdict: Math.abs(composite) <= within ? 'level' : composite > 0 ? 'strong' : 'weak' };
  };
  const itself = part(mine, level.a, SUBCLASS_BAND);
  // The second set of dice is only for a change, and most need none.
  if (itself.verdict !== 'level' && !level.b) level = { ...level, b: (await levelAt(1000, level.by, cfg, against)).level };
  const out = { ...told, level, mine, itself, whole: part(mine, level.theirs, band), class: part(level.a, level.theirs, band),
    tune: itself.verdict === 'level' ? null
      : { against: `the level of ${cls.name}`, measured: { mine, sibling: level.a, siblingB: level.b } } };
  return { ...out, words: wordsFor(cls, out) };
}

/* ------------------------------------------------------------------ */
/* the words                                                           */
/* ------------------------------------------------------------------ */

const pct = (n) => `${Math.round(Math.abs(n) * 100)}%`;
const off = (n) => (Math.round(Math.abs(n) * 100) ? `${pct(n)} ${n > 0 ? 'stronger' : 'weaker'}` : 'level');

/**
 * For the screen: { line, why: [], parts: [], notJudged }. The percent is the
 * average of damage, survival and control, as everywhere on the bench.
 */
function wordsFor(cls, { closest, against, level, whole, class: own, itself, judging: sees }) {
  const how = closest.how === 'chosen' ? 'the class you chose' : closest.sure === 'tie' ? 'one of the closest standard classes'
    : closest.sure === 'far' ? 'though no standard class is much like it' : 'the closest standard class';
  const share = `${sees.seen} of ${sees.all} features of this hero ${sees.seen === 1 ? 'is' : 'are'} in the measure.`;
  if (!sees.judged) {
    return { line: `Not judged against ${against.name}, ${how}: ${share}`, why: closest.why, parts: [], notJudged: sees.words };
  }
  const usual = `${own.band === CLASS_BAND ? 'Standard classes that are alike' : 'Four in five pairs of standard classes'} lie up to ${pct(own.band)} apart by this measure`;
  return {
    line: `Measured against ${against.name}, ${how}: ${off(whole.composite)}.`,
    why: closest.why,
    parts: [
      own.verdict === 'level' ? `The class ${cls.name} by itself: ${off(own.composite)}. ${usual}, so that is nothing out of the way.`
        : `The class ${cls.name} by itself: ${off(own.composite)}. ${usual}, so look at the class. No subclass is changed for it.`,
      `This subclass beside ${level.by.length > 1 ? `the ${level.by.length} subclasses of ${cls.name} that can be measured` : `the class without one, and what ${against.name} gets from its own`}: ${off(itself.composite)}. This is what the balance goes by.`,
      share,
    ],
    notJudged: sees.words,
  };
}
