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
 * The level of the class is the middle one of its subclasses as they are
 * written, this one among them: the hero as it is really played, and one that
 * is far too strong does not move it. Nothing is tuned towards it
 *   - when only one subclass can be measured: it has nothing to be balanced by.
 *     (What an SRD subclass adds to the closest class is no measure. That is
 *     nothing at all for most of the twelve, and very much for the Monk.)
 *   - when the two in the middle do not agree
 *   - upwards, when the hero is as strong as the closest standard one already,
 *     or when a part of the subclass is not in the measure: a number would then
 *     make up for words that do the work at the table.
 *
 * What the simulator cannot play is "not judged": no word of weak or strong,
 * and no number is changed for it.
 *
 * All of it goes by one campaign, `campaign`, or the first without it: who is
 * judged, the bands, the parts of the number. The level of a class is kept and
 * handed on, so one from the written campaign says so in its `mark`, and one
 * without is from the first. It is refused in any other.
 */

import { inWords } from '../core/store.js';
import { closestClass, TIE } from './closest.js';
import { inert, notWeighed, notWeighedWords, ruled } from './executable.js';
import { playFitted } from './fitted.js';
import { CAMPAIGN, isWritten, markOf, rulesFor } from './measured.js';
import { notJudged, shows, strikesInWords, withClass } from './ownhero.js';
import { OTHER, score, SIBLING, wordOf } from './tune.js';

/** The first campaign's: the same as between two subclasses of one class, for that is what is compared. */
export const SUBCLASS_BAND = rulesFor(CAMPAIGN).band;
/**
 * Between two classes 10 % says nothing: four in five pairs of the twelve SRD
 * heroes lie within this one. How the pairs lie is in the proof beside it
 * (scales/subclass-numbers.js). A standard class and the one closest to it by
 * closest.js are nearer to each other than pairs by chance are in the written
 * campaign, since its measure 2, so there is a narrower band for a class whose
 * closest one is clear: apartOf(). In the first campaign they are not, and both
 * bands are the same. This is the first one's; rulesFor() has those of the other.
 */
export const CLASS_BAND = rulesFor(CAMPAIGN).any;

/** Is the class it stands beside the one most like it, and no other nearly as much? One the DM chose may be another. */
const isNearest = (closest) => closest.sure === 'clear' && !closest.runnersUp.some((r) => closest.like - r.like < TIE);
/** How far apart a class and the one beside it may be and it is still nothing out of the way: { apart, nearest }. */
export function apartOf(closest, campaign = null) {
  const { any, alike } = rulesFor(campaign);
  const nearest = alike < any && isNearest(closest);
  return { apart: nearest ? alike : any, nearest };
}

/** The last three are measures of the written campaign, and no answer of the first has them. */
const KEYS = ['stDpr', 'dpr', 'fallRate', 'wipeRate', 'cpa', 'downRate', 'hits', 'hurt', 'helps'];
const each = (list, fn) => Object.fromEntries(KEYS.filter((k) => list[0][k] !== undefined).map((k) => [k, fn(k)]));
const average = (list) => each(list, (k) => list.reduce((n, m) => n + m[k], 0) / list.length);

async function measure(cfg, seeds, pause) {
  const runs = [];
  for (const seed of seeds) {
    runs.push(playFitted({ ...cfg, seed }).metrics);
    // eslint-disable-next-line no-await-in-loop
    if (pause) await pause();
  }
  return average(runs);
}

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
 * or strong. It is not when
 *   magic     its magic cannot be cast
 *   pool      a pool of its class is spent on nothing
 *   others    a quarter of its features are for others
 *   strikes   its second attack is only in words
 *   little    more than half of what has a part in a fight is missing. The
 *             standard hero is no excuse: of a Thief 18 in 19 are
 *   subclass  half of the subclass by itself is missing, or all of it
 *   unseen    only in the written campaign, and only after it was played: every fight went just as for the
 *             class without it. measureOwn() says that, not this
 * A hero with 12 of 15 features missing measured 81 % weaker than a Wizard, and
 * that was the 12.
 */
export function judging(cls, sub, closestId, book, campaign = null) {
  const mine = notJudged(cls, sub, book, campaign);
  const its = book.sources.classes.find((c) => c.id === closestId);
  const theirSub = (its.subclasses || []).find((s) => s.id === SIBLING[closestId]);
  const [itsRules, theirRules] = [its, theirSub].map((x) => x && ruled(x, closestId, book.sources.srdEffects));
  const theirs = notJudged(itsRules, theirRules, book, campaign);
  const both = (a, b) => ({ features: [...(a.features || []), ...(b?.features || [])] });
  const ofClass = new Set((cls.features || []).map((f) => f.name));
  const why = [];
  if (mine.magic === false) why.push('magic');
  if (mine.parts.some((p) => p.why === 'pool' && ofClass.has(p.name))) why.push('pool');
  if (mine.parts.filter((p) => p.why === 'others').length * 4 >= mine.all) why.push('others');
  if (strikesInWords(cls) || strikesInWords(sub)) why.push('strikes');
  if (mine.hero.missing * 2 > mine.hero.fights) why.push('little');
  if (mine.own.missing * 2 >= mine.own.fights) why.push('subclass');
  const left = { whole: notWeighed(both(cls, sub), both(itsRules, theirRules), book, campaign), class: notWeighed(cls, itsRules, book, campaign), itself: notWeighed(sub, null, book, campaign) };
  // A pressed button is no feature in the measure when nothing it does is weighed.
  const pressed = both(cls, sub).features.filter((f) => (f.effects || []).some((e) => inert(e, null, campaign) === 'all')
    && !f.effects.some((e) => shows(e, book, campaign) && inert(e, null, campaign) !== 'all') && !mine.parts.some((p) => p.name === f.name)).length;
  return { judged: !why.length, why, share: mine.share, all: mine.all, seen: mine.seen - pressed, own: mine.own,
    theirShare: theirs.share, theirAll: theirs.all, theirSeen: theirs.seen, parts: mine.parts,
    words: isWritten(campaign) ? [...why.map((w) => WHY[w](mine)), mine.words].filter(Boolean).join(' ') : mine.words, left };
}

/** Each reason not to judge, in a sentence. The first campaign has none of these, for its answers are kept as they were. */
const WHY = {
  magic: () => '',      // notJudged() says it
  pool: () => '',       // and this too
  others: () => 'A quarter of its features or more are for others.',
  strikes: () => 'Its second attack is only in words, so half of its blows would be missing.',
  little: () => 'More than half of what this hero has for a fight is not in the measure.',
  subclass: ({ own }) => (own.missing < own.fights ? 'Half of the subclass by itself or more is not in the measure.' : 'Nothing of the subclass by itself is in the measure.'),
  unseen: () => 'It played every fight just as its class does without it, so no rule of it was ever used.',
};
const same = (a, b) => ['hits', 'hurt', 'helps'].every((k) => a[k] === b[k]);

const middle = (list) => each(list, (k) => {
  const at = list.map((m) => m[k]).sort((x, y) => x - y);
  return (at[Math.floor((at.length - 1) / 2)] + at[Math.floor(at.length / 2)]) / 2;
});

/** An even number has two in the middle, and what lies between two that differ is the level of neither. */
function agree(list, level, band) {
  const off = list.map((m) => score(m, level).composite).sort((x, y) => x - y);
  const half = off.length / 2;
  return off.length % 2 === 1 || (Math.abs(off[half - 1]) <= band && Math.abs(off[half]) <= band);
}

/**
 * The level of a class at one set of seeds: { theirs, level, mine: { subclass
 * id: metrics } }. With one subclass it is the class without it, and `bare` is
 * the closest class without its own.
 */
async function levelAt(from, by, { cls, subs, sources, monsters, spells, mechanics, seeds = 6, maxLevel = 20, pause = null, campaign = null }, against) {
  const all = withClass(sources, cls);
  const run = (classId, subclassId, homebrew = []) => measure({ monsters, spells, mechanics, maxLevel, campaign,
    sources: { ...all, homebrew }, classId, subclassId }, seedsFrom(from, seeds), pause);
  const mine = {};
  if (by.length > 1) {
    // eslint-disable-next-line no-await-in-loop
    for (const s of subs.filter((x) => by.includes(x.id))) mine[s.id] = await run(cls.id, s.id, [s]);
    return { mine, level: middle(Object.values(mine)), bare: null };
  }
  return { mine, level: await run(cls.id, null), bare: await run(against.classId, null) };
}

/**
 * One subclass of a class of your own.
 *
 * @param {object} cfg { cls, sub, subs, sources, monsters, spells, mechanics,
 *                       seeds, maxLevel, pause, level, campaign }
 *   `sub` and `subs` have their effects (acceptSuggestions). `subs` are ALL the
 *   subclasses of the class, as they are written: its level does not move while
 *   they are tuned. `level` is what an earlier answer gave back for this class,
 *   so that it is measured once. It is plain data, for a worker and back.
 *   `campaign` is the written campaign itself; without it the first is played.
 * @returns {{ closest, against, judging, level, mine, whole, class, itself, tune, words }}
 *   whole, class, itself   { composite, axes, band, verdict }, verdict 'level',
 *                          'weak', 'atleast' or 'strong'; null when it is not judged. Of
 *                          the only subclass `itself` is 'alone', and says what
 *                          it adds to the class. Each has `left`, what no fight
 *                          weighs in it: with something there it is never 'weak'
 *   itself.hold   why nothing is tuned though it is not level: 'alone',
 *                 'split', 'words' or 'whole'; else null
 *   tune   { against, measured, levelAt }: spread it into what tune() is given, with
 *          `sources` from withClass(), and the subclass is balanced by the
 *          level of its class. Null when there is nothing to tune
 */
export async function measureOwn(cfg) {
  const { cls, sub, sources, monsters, spells, mechanics, seeds = 6, maxLevel = 20, pause = null, campaign = null } = cfg;
  const book = { sources, spells, mechanics, notCast: campaign?.notCast?.spells };
  const { band: within } = rulesFor(campaign);
  if (cfg.level && (cfg.level.mark || markOf(null)) !== markOf(campaign)) throw new Error(OTHER);
  const subs = (cfg.subs || []).some((s) => s.id === sub.id) ? cfg.subs : [...(cfg.subs || []), sub];
  const { closest, against } = besideOf(cls, sources);
  const { apart, nearest } = apartOf(closest, campaign);
  const sees = judging(cls, sub, closest.id, book, campaign);
  const told = { closest, against, judging: sees };
  const nothing = (judged, level) => { const it = { ...told, judging: judged, level, mine: null, whole: null, class: null, itself: null, tune: null }; return { ...it, words: wordsFor(cls, it) }; };
  // No campaign is played for a hero the simulator cannot play as itself.
  if (!sees.judged) return nothing(sees, cfg.level || null);
  const play = (more, from = 0) => measure({ monsters, spells, mechanics, maxLevel, campaign, ...more }, seedsFrom(from, seeds), pause);
  let { level } = cfg;
  if (!level) {
    let by = subs.filter((s) => judging(cls, s, closest.id, book, campaign).judged).map((s) => s.id);
    let first = await levelAt(0, by, { ...cfg, subs }, against);
    // One that does nothing in any fight is no part of the level: two of those would drag down a third that works.
    // Only the written campaign asks, for the answers of the first are kept.
    let idle = null;
    if (isWritten(campaign) && by.length > 1) {
      const without = await play({ sources: { ...withClass(sources, cls), homebrew: [] }, classId: cls.id, subclassId: null });
      const works = by.filter((id) => !same(first.mine[id], without));
      if (works.length < by.length) {
        idle = without;
        const mine = Object.fromEntries(works.map((id) => [id, first.mine[id]]));
        first = works.length > 1 ? { mine, level: middle(Object.values(mine)), bare: null } : await levelAt(0, works, { ...cfg, subs }, against);
        by = works;
      }
    }
    level = { by, a: first.level, b: null, c: null, bare: first.bare, mine: first.mine, agree: agree(Object.values(first.mine), first.level, within), ...(idle ? { idle } : {}),
      theirs: await play({ sources: { ...sources, homebrew: [] }, classId: against.classId, subclassId: against.subclassId }),
      ...(isWritten(campaign) ? { mark: markOf(campaign) } : {}) };
  }
  // `subs` are as their author wrote them, and `sub` may have a balanced number by now.
  const rulesOf = (s) => JSON.stringify((s?.features || []).map((f) => f.effects || []));
  const asWritten = rulesOf(subs.find((s) => s.id === sub.id)) === rulesOf(sub);
  const mine = (asWritten && level.mine[sub.id]) || await play({ sources: { ...withClass(sources, cls), homebrew: [sub] }, classId: cls.id, subclassId: sub.id });
  // With one subclass or none that does something, the level is the class without any.
  const without = level.idle || (isWritten(campaign) && level.by.length < 2 ? level.a : null);
  if (without && same(mine, without)) return nothing({ ...sees, judged: false, why: ['unseen'], words: [WHY.unseen(), sees.words].filter(Boolean).join(' ') }, level);
  const part = (m, to, band, left) => {
    const { axes, composite } = score(m, to);
    const word = wordOf(composite, left, band);
    return { axes, composite, band, left, verdict: { over: 'strong', under: 'weak' }[word] || word };
  };
  const whole = part(mine, level.theirs, apart, sees.left.whole);
  const itself = part(mine, level.a, within, sees.left.itself);
  itself.hold = null;
  if (level.by.length < 2) Object.assign(itself, { verdict: 'alone', band: null, hold: 'alone' });
  else if (itself.verdict !== 'level' && !level.agree) itself.hold = 'split';
  else if (itself.verdict === 'atleast' || (itself.verdict === 'weak' && sees.own.missing)) itself.hold = 'words';
  else if (itself.verdict === 'weak' && whole.composite >= 0) itself.hold = 'whole';
  const tunes = !itself.hold && itself.verdict !== 'level';
  // The second set of dice is only for a change, and most need none.
  if (tunes && !level.b) level = { ...level, b: (await levelAt(1000, level.by, { ...cfg, subs }, against)).level };
  const out = { ...told, level, mine, itself, whole, class: { ...part(level.a, level.bare || level.theirs, apart, sees.left.class), ...(nearest ? { nearest } : {}) },
    tune: tunes ? { left: itself.left, against: `the level of ${cls.name}`, measured: { mine, sibling: level.a, siblingB: level.b, siblingC: level.c || null },
      levelAt: async (set) => (await levelAt(set[0], level.by, { ...cfg, subs, seeds: set.length }, against)).level } : null };
  return { ...out, words: wordsFor(cls, out) };
}

/* ------------------------------------------------------------------ */
/* the words                                                           */
/* ------------------------------------------------------------------ */

const pct = (n) => `${Math.round(Math.abs(n) * 100)}%`;
const off = (n, left = []) => (!Math.round(Math.abs(n) * 100) ? 'level' : n > 0 ? `${pct(n)} stronger`
  : left?.length ? `at least level, and ${pct(n)} weaker without what is not weighed` : `${pct(n)} weaker`);

const AXES = [['dDmg', 'damage'], ['dSurv', 'toughness'], ['dCtl', 'help for its friends']];

/** What is said of the class itself. An average of nothing can be two large faults that cancel, so each part is
 * looked at. In the written campaign that would say nothing: of the pairs of standard classes that are level by it, nine in ten
 * have a part further apart than the band for the average, and no band for the parts is made. So they are told, and that is said. */
export function classWords(name, own, beside) {
  const written = 'dCtl' in own.axes;
  const parts = AXES.filter(([k]) => k in own.axes);
  const each1 = parts.map(([k, word]) => `${word} ${off(own.axes[k])}`).join(', ');
  const usual = own.nearest ? `Four in five standard classes lie no more than ${pct(own.band)} from the one most like them by this measure`
    : `Four in five pairs of standard classes lie up to ${pct(own.band)} apart by this measure`;
  const apart = parts.filter(([k]) => !written && Math.abs(own.axes[k]) > own.band).map(([, word]) => word);
  const then = own.verdict === 'atleast' ? 'Something in the class is not weighed, so nobody can call it weak for that.' : own.verdict !== 'level' ? `${usual}, so look at the class. No subclass is changed for it.`
    : apart.length ? `${usual}, and on the average it is within that, but not in ${inWords(apart)}: look there in the class.`
      : `${usual}, so that is nothing out of the way.${written ? ' Each part by itself often lies further apart than that, between standard classes too.' : ''}`;
  return `The class ${name} by itself, beside ${beside}: ${off(own.composite, own.left)} (${each1}). ${then}`;
}

const HOLD = {
  split: () => 'Its subclasses do not agree with each other on how strong this class is, so no number is changed.',
  words: () => 'A part of this subclass is only words or a rule no fight shows, so no number is made stronger to make up for it.',
  whole: (name) => `With it the hero is already as strong as ${name}, so no number is made stronger.`,
};

/** What is said of the subclass by itself, and what the balance does about it. */
function itselfWords(cls, { level, itself, against }) {
  if (itself.hold === 'alone') {
    return `This subclass beside the class without one: ${off(itself.composite, itself.left)}. One subclass alone has nothing to be balanced against, so no number is changed.`;
  }
  return `This subclass beside the middle of the ${level.by.length} subclasses of ${cls.name} that can be measured, this one among them: ${off(itself.composite, itself.left)}. ${
    itself.hold ? HOLD[itself.hold](against.name) : 'This is what the balance goes by.'}`;
}

const SURE = { tie: 'one of the closest standard classes', far: 'though no standard class is much like it',
  unknown: 'though its record says too little to be sure', clear: 'the closest standard class' };

/**
 * For the screen: { line, why: [], parts: [], notJudged }. The percent is the
 * average of its parts, as everywhere on the bench.
 */
function wordsFor(cls, out) {
  const { closest, against, level, whole, class: own, judging: sees } = out;
  const how = { chosen: 'the class you chose', said: 'the class its record names' }[closest.how] || SURE[closest.sure];
  const share = `${sees.seen} of ${sees.all} features of this hero ${sees.seen === 1 ? 'is' : 'are'} in the measure`;
  if (!sees.judged) {
    return { line: `Not judged against ${against.name}, ${how}: ${share}.`, why: closest.why, parts: [], notJudged: sees.words };
  }
  return {
    line: `Measured against ${against.name}, ${how}: ${off(whole.composite, whole.left)}.`,
    why: closest.why,
    parts: [
      classWords(cls.name, own, level.bare ? `the ${closest.name}, both without a subclass` : against.name),
      itselfWords(cls, out),
      `${share}, and ${sees.theirSeen} of ${sees.theirAll} of ${against.name}.`,
    ],
    notJudged: [sees.words, notWeighedWords(whole.left)].filter(Boolean).join(' '),
  };
}
