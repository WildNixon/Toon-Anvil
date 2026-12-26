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
 */

import { inWords } from '../core/store.js';
import { runCampaign } from './campaign.js';
import { closestClass } from './closest.js';
import { inert, notWeighed, notWeighedWords, ruled } from './executable.js';
import { notJudged, shows, strikesInWords, withClass } from './ownhero.js';
import { score, SIBLING, wordOf } from './tune.js';

/** The same as between two subclasses of one class: that is what is compared. */
export const SUBCLASS_BAND = 0.10;
/**
 * Between two classes 10 % says nothing. The twelve SRD heroes by this measure
 * (measured.js: 4), 24 campaigns each: of the 66 pairs 16 lie within 10 %. Half
 * lie within 34 %, four in five within 73 %, and the furthest are 121 % apart;
 * the first 12 campaigns and the last 12 say the same. The class closest to a
 * standard one by closest.js is no nearer than any other: 1 to 81 %, half of
 * them within 31 %. So there is one band for all, and not a narrower one for
 * those that are alike.
 */
export const CLASS_BAND = 0.75;

const KEYS = ['stDpr', 'dpr', 'fallRate', 'wipeRate', 'cpa', 'downRate'];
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
 * A hero with 12 of 15 features missing measured 81 % weaker than a Wizard, and
 * that was the 12.
 */
export function judging(cls, sub, closestId, book) {
  const mine = notJudged(cls, sub, book);
  const its = book.sources.classes.find((c) => c.id === closestId);
  const theirSub = (its.subclasses || []).find((s) => s.id === SIBLING[closestId]);
  const [itsRules, theirRules] = [its, theirSub].map((x) => x && ruled(x, closestId, book.sources.srdEffects));
  const theirs = notJudged(itsRules, theirRules, book);
  const both = (a, b) => ({ features: [...(a.features || []), ...(b?.features || [])] });
  const ofClass = new Set((cls.features || []).map((f) => f.name));
  const why = [];
  if (mine.magic === false) why.push('magic');
  if (mine.parts.some((p) => p.why === 'pool' && ofClass.has(p.name))) why.push('pool');
  if (mine.parts.filter((p) => p.why === 'others').length * 4 >= mine.all) why.push('others');
  if (strikesInWords(cls) || strikesInWords(sub)) why.push('strikes');
  if (mine.hero.missing * 2 > mine.hero.fights) why.push('little');
  if (mine.own.missing * 2 >= mine.own.fights) why.push('subclass');
  const left = { whole: notWeighed(both(cls, sub), both(itsRules, theirRules)), class: notWeighed(cls, itsRules), itself: notWeighed(sub) };
  // A pressed button is no feature in the measure when nothing it does is weighed.
  const pressed = both(cls, sub).features.filter((f) => (f.effects || []).some((e) => inert(e) === 'all')
    && !f.effects.some((e) => shows(e, book) && inert(e) !== 'all') && !mine.parts.some((p) => p.name === f.name)).length;
  return { judged: !why.length, why, share: mine.share, all: mine.all, seen: mine.seen - pressed, own: mine.own,
    theirShare: theirs.share, theirAll: theirs.all, theirSeen: theirs.seen, parts: mine.parts, words: mine.words, left };
}

const middle = (list) => each((k) => {
  const at = list.map((m) => m[k]).sort((x, y) => x - y);
  return (at[Math.floor((at.length - 1) / 2)] + at[Math.floor(at.length / 2)]) / 2;
});

/** An even number has two in the middle, and what lies between two that differ is the level of neither. */
function agree(list, level) {
  const off = list.map((m) => score(m, level).composite).sort((x, y) => x - y);
  const half = off.length / 2;
  return off.length % 2 === 1 || (Math.abs(off[half - 1]) <= SUBCLASS_BAND && Math.abs(off[half]) <= SUBCLASS_BAND);
}

/**
 * The level of a class at one set of seeds: { theirs, level, mine: { subclass
 * id: metrics } }. With one subclass it is the class without it, and `bare` is
 * the closest class without its own.
 */
async function levelAt(from, by, { cls, subs, sources, monsters, spells, mechanics, seeds = 6, maxLevel = 20, pause = null }, against) {
  const all = withClass(sources, cls);
  const run = (classId, subclassId, homebrew = []) => measure({ monsters, spells, mechanics, maxLevel,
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
 *                       seeds, maxLevel, pause, level }
 *   `sub` and `subs` have their effects (acceptSuggestions). `subs` are ALL the
 *   subclasses of the class, as they are written: its level does not move while
 *   they are tuned. `level` is what an earlier answer gave back for this class,
 *   so that it is measured once. It is plain data, for a worker and back.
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
  const { cls, sub, sources, monsters, spells, mechanics, seeds = 6, maxLevel = 20, pause = null } = cfg;
  const book = { sources, spells, mechanics };
  const subs = (cfg.subs || []).some((s) => s.id === sub.id) ? cfg.subs : [...(cfg.subs || []), sub];
  const { closest, against } = besideOf(cls, sources);
  const sees = judging(cls, sub, closest.id, book);
  const told = { closest, against, judging: sees };
  // No campaign is played for a hero the simulator cannot play as itself.
  if (!sees.judged) {
    const nothing = { ...told, level: cfg.level || null, mine: null, whole: null, class: null, itself: null, tune: null };
    return { ...nothing, words: wordsFor(cls, nothing) };
  }
  const play = (more, from = 0) => measure({ monsters, spells, mechanics, maxLevel, ...more }, seedsFrom(from, seeds), pause);
  let { level } = cfg;
  if (!level) {
    const by = subs.filter((s) => judging(cls, s, closest.id, book).judged).map((s) => s.id);
    const first = await levelAt(0, by, { ...cfg, subs }, against);
    level = { by, a: first.level, b: null, c: null, bare: first.bare, mine: first.mine, agree: agree(Object.values(first.mine), first.level),
      theirs: await play({ sources: { ...sources, homebrew: [] }, classId: against.classId, subclassId: against.subclassId }) };
  }
  // `subs` are as their author wrote them, and `sub` may have a balanced number by now.
  const rulesOf = (s) => JSON.stringify((s?.features || []).map((f) => f.effects || []));
  const asWritten = rulesOf(subs.find((s) => s.id === sub.id)) === rulesOf(sub);
  const mine = (asWritten && level.mine[sub.id]) || await play({ sources: { ...withClass(sources, cls), homebrew: [sub] }, classId: cls.id, subclassId: sub.id });
  const band = CLASS_BAND;
  const part = (m, to, within, left) => {
    const { axes, composite } = score(m, to);
    const word = wordOf(composite, left, within);
    return { axes, composite, band: within, left, verdict: { over: 'strong', under: 'weak' }[word] || word };
  };
  const whole = part(mine, level.theirs, band, sees.left.whole);
  const itself = part(mine, level.a, SUBCLASS_BAND, sees.left.itself);
  itself.hold = null;
  if (level.by.length < 2) Object.assign(itself, { verdict: 'alone', band: null, hold: 'alone' });
  else if (itself.verdict !== 'level' && !level.agree) itself.hold = 'split';
  else if (itself.verdict === 'atleast' || (itself.verdict === 'weak' && sees.own.missing)) itself.hold = 'words';
  else if (itself.verdict === 'weak' && whole.composite >= 0) itself.hold = 'whole';
  const tunes = !itself.hold && itself.verdict !== 'level';
  // The second set of dice is only for a change, and most need none.
  if (tunes && !level.b) level = { ...level, b: (await levelAt(1000, level.by, { ...cfg, subs }, against)).level };
  const out = { ...told, level, mine, itself, whole, class: part(level.a, level.bare || level.theirs, band, sees.left.class),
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

const AXES = [['dDmg', 'damage'], ['dSurv', 'toughness']];

/** What is said of the class itself. An average of nothing can be two large faults that cancel, so each part is looked at. */
export function classWords(name, own, beside) {
  const each1 = AXES.map(([k, word]) => `${word} ${off(own.axes[k])}`).join(', ');
  const usual = `Four in five pairs of standard classes lie up to ${pct(own.band)} apart by this measure`;
  const apart = AXES.filter(([k]) => Math.abs(own.axes[k]) > own.band).map(([, word]) => word);
  const then = own.verdict === 'atleast' ? 'Something in the class is not weighed, so nobody can call it weak for that.' : own.verdict !== 'level' ? `${usual}, so look at the class. No subclass is changed for it.`
    : apart.length ? `${usual}, and on the average it is within that, but not in ${inWords(apart)}: look there in the class.`
      : `${usual}, so that is nothing out of the way.`;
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
 * average of damage and toughness, as everywhere on the bench.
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
