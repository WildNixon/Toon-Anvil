/**
 * The form of a scale, and the one place that turns the number of one into a word.
 *
 * A scale says how strong a thing is beside those of the rules. It is a plain
 * object in a file of its own:
 *
 *   id, v       its name, and the version of its form
 *   for         the kinds of thing it is for: ['subclass']
 *   measures    in words, for the fold "How good this measure is"
 *   data        the file of its numbers, written by tools/scales.mjs, or null
 *   fights      true: it plays fights, so it runs in the lanes and its answers are kept
 *   can(thing, ctx)      null, or why it cannot be measured, in words
 *   measure(thing, ctx)  the answer, at once or later: { parts, seen, forYou, claimed, measured, low, high, atLeast }
 *   line        how far off is still level: a number, [[from this rank on, so far], ...],
 *               or a function of the answer. null: it describes and never judges
 *   mayJudge(answer)     { over, under, why }: which way it may say a word
 *   offer(thing, answer) a change of a number, or null. Only a scale with a line may have one
 *
 * `line: null` is the guard: without it there is no word and no offer, whatever
 * else the scale says. No screen compares a number with a line by itself.
 */

const PARTS = ['id', 'v', 'for', 'measures', 'fights', 'can', 'measure', 'mayJudge'];

/** A scale as it must be, or an error that says what is wrong with it. */
export function asScale(scale) {
  const none = PARTS.filter((k) => scale[k] === undefined);
  if (none.length) throw new Error(`The scale ${scale.id || 'without a name'} does not say: ${none.join(', ')}.`);
  if (scale.line === undefined) throw new Error(`The scale ${scale.id} does not say its line. One that only describes says null.`);
  if (scale.line === null && scale.offer) throw new Error(`The scale ${scale.id} has no line, so it may offer no change.`);
  return Object.freeze(scale);
}

/** How far off is still level for this answer, or null when the scale has no line. */
export function lineAt(scale, answer) {
  const { line } = scale;
  if (line === null) return null;
  if (typeof line === 'function') return line(answer);
  if (typeof line === 'number') return line;
  return line.filter(([from]) => (answer.claimed ?? 0) >= from).at(-1)?.[1] ?? null;
}

/**
 * 'over', 'level', 'under', or null: no word, so the number is shown and nothing
 * is said of it. Null is the answer without a line, without a number, and on a
 * side where the scale may not judge.
 */
export function wordOf(scale, answer) {
  const line = lineAt(scale, answer);
  if (line === null || !Number.isFinite(answer?.measured)) return null;
  const off = answer.measured - (answer.claimed ?? 0);
  const word = Math.abs(off) <= line ? 'level' : off > 0 ? 'over' : 'under';
  return word === 'level' || scale.mayJudge(answer)[word] ? word : null;
}

/** What it offers to change, or null: never without a line, and never for what is level or has no word. */
export const offerOf = (scale, thing, answer) => (scale.offer && ['over', 'under'].includes(wordOf(scale, answer)) ? scale.offer(thing, answer) || null : null);

/** The scale for a kind of thing, or null: most kinds have none. */
export const scaleFor = async (kind) => (kind === 'subclass' ? (await import('./subclass.js')).default : null);
