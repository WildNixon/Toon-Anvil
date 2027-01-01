/**
 * A die the DM sends to a player to roll, with what each result does.
 *
 * It travels as a word (core/words.js) that begins "Roll 2d6", so a server and
 * a phone that know nothing of it still show it as words to read. A phone that
 * knows it puts a button to the word: the roll goes into the log as every roll
 * does, under a label the desk knows it by.
 */

const FACES = [4, 6, 8, 10, 12, 20, 100];
const DICE = /^(\d{1,2})?d(100|20|12|10|8|6|4)(?:\s?([+-])\s?(\d{1,2}))?$/i;
const range = (e) => (e.to > e.from ? `${e.from}-${e.to}` : String(e.from));

/** "2d6+1" as { n, faces, plus }, or null. */
export function readDice(words) {
  const m = DICE.exec(String(words || '').trim());
  if (!m) return null;
  const n = Number(m[1] || 1);
  return n >= 1 && n <= 20 ? { n, faces: Number(m[2]), plus: m[3] ? Number(`${m[3]}${m[4]}`) : 0 } : null;
}
export const diceWords = (d) => `${d.n > 1 ? d.n : ''}d${d.faces}${d.plus ? `${d.plus > 0 ? '+' : ''}${d.plus}` : ''}`;
export const diceSpan = (d) => [d.n + d.plus, d.n * d.faces + d.plus];
/** The label its roll has in the log. */
export const dieLabel = (d) => `For the DM: ${diceWords(d)}`;

/** The lines the DM typed, "2-6: you catch the rope", as [{ from, to, text }]. Lines without a number are left out. */
export function readEffects(words) {
  return String(words || '').split(/\n|;\s*/).map((l) => /^\s*(\d{1,3})(?:\s*(?:-|\u2013|to)\s*(\d{1,3}))?\s*[:.)]?\s+(\S.*)$/.exec(l)).filter(Boolean)
    .map((m) => ({ from: Number(m[1]), to: Number(m[2] || m[1]), text: m[3].trim() })).filter((e) => e.to >= e.from);
}
export const effectAt = (effects, total) => effects.find((e) => total >= e.from && total <= e.to)?.text || '';

/**
 * The word that is sent: "Roll 2d6: the fall. 2-6 you catch the rope; 7-12 you fall." The full stop ends what it is
 * for and a semicolon ends an effect, so neither stands inside one. It is never cut: whoever sends it looks at its length.
 */
export function dieWord({ dice, why = '', effects = [] }) {
  const clean = (t) => t.replace(/[.;]+/g, ',').replace(/,\s*$/, '').trim();
  const lines = effects.map((e) => `${range(e)} ${clean(e.text)}`).join('; ');
  return `Roll ${diceWords(dice)}${clean(why) ? `: ${clean(why)}` : ''}.${lines ? ` ${lines}.` : ''}`;
}
/** The same, read back on a phone: { dice, why, effects }, or null when the word is no die. */
export function readDieWord(text) {
  const m = /^Roll (\S+?)(?::\s*([^.]*))?\.(?:\s+(.*))?$/s.exec(String(text || '').trim());
  const dice = m && readDice(m[1]);
  if (!dice) return null;
  // Only the shape dieWord() makes is a die. "Roll d6. Then two of you go left" is a word to answer.
  const parts = (m[3] || '').replace(/\.$/, '').split(/;\s*/).filter(Boolean);
  if (parts.some((p) => !/^\d{1,3}(?:-\d{1,3})? \S/.test(p))) return null;
  return { dice, why: (m[2] || '').trim(), effects: readEffects(parts.map((p) => p.replace(/^(\S+) /, '$1: ')).join('\n')) };
}

/** Throw them. `rnd` gives numbers from 0 up to 1. */
export function throwDice(d, rnd = Math.random) {
  const faces = Array.from({ length: d.n }, () => 1 + Math.floor(rnd() * d.faces));
  return { faces, total: faces.reduce((a, b) => a + b, 0) + d.plus };
}

/** The dice a text names with what they do: "takes 7 (2d6) bludgeoning damage" is { dice, why: 'bludgeoning damage' }. */
export function diceIn(text) {
  return [...String(text || '').matchAll(/\((\d{1,2}d(?:100|20|12|10|8|6|4)(?:\s?[+-]\s?\d{1,2})?)\)\s*([a-z]+ damage)?/gi)]
    .map((m) => ({ dice: readDice(m[1].replace(/\s/g, '')), why: (m[2] || '').toLowerCase() })).filter((x) => x.dice);
}
