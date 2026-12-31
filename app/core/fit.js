/**
 * FIT - how many foes suit this party. All of it is counted here, by the 2024
 * budget (rules2024.js): a model is never asked what is fair. It may only say in
 * the scene why there are more or fewer of them, and it is held to say no number.
 */

import { hardness } from './screen.js';

const MOST = 20;

/**
 * The foes of a scene made to fit: { counts: { id: n }, was, now, foes }, `was`
 * and `now` as hardness() says them, or null when it fits already or nothing
 * can be done by their number. A foe the book has once is not made two, unless
 * there is nobody else. Nobody is taken out altogether: the scene names them.
 * A hard fight is never made an easy one: it stops at the last step before that.
 */
export function fitFight(foes, levels) {
  const all = foes.filter((f) => f.stat && f.count > 0).map((f) => ({ ...f }));
  if (!all.length || !levels.length) return null;
  const rate = (list) => hardness(list, levels);
  const was = rate(all);
  if (['Moderate', 'Not rated'].includes(was.word)) return null;
  const xp = (f) => rate([{ ...f, count: 1 }]).xp;
  const crowd = all.some((f) => f.count > 1) ? all.filter((f) => f.count > 1) : [...all].sort((a, b) => xp(a) - xp(b)).slice(0, 1);
  // The largest crowd gives and takes first. Of two as large, the weaker ones.
  const next = (can) => crowd.filter(can).sort((a, b) => b.count - a.count || xp(a) - xp(b))[0];
  if (was.word === 'Low') {
    for (let f = next((x) => x.count < MOST); f && rate(all).word === 'Low'; f = next((x) => x.count < MOST)) f.count += 1;
    // One too many for the middle: then one less, and it stays easy.
    if (rate(all).word !== 'Moderate') return null;
  } else {
    for (let f = next((x) => x.count > 1); f && ['High', 'Past high'].includes(rate(all).word); f = next((x) => x.count > 1)) {
      f.count -= 1;
      if (rate(all).word === 'Low') { f.count += 1; break; }
    }
  }
  const now = rate(all);
  return now.xp === was.xp ? null : { counts: Object.fromEntries(all.map((f) => [f.id, f.count])), was, now, foes: all.map((f, i) => ({ id: f.id, name: f.name, was: foes.filter((x) => x.stat && x.count > 0)[i].count, now: f.count })) };
}

/** "Thug: 2 instead of 5. The fight is moderate for this party, and was past high." */
export const fitWords = (fit) => `${fit.foes.filter((f) => f.was !== f.now).map((f) => `${f.name}: ${f.now} instead of ${f.was}`).join('. ')}. ${fit.now.word === fit.was.word ? `It is still ${fit.now.word.toLowerCase()} for this party: ${fit.foes.some((f) => f.now > 1) ? 'one fewer would make it too easy' : 'fewer than one of each there cannot be'}.` : `The fight is ${fit.now.word.toLowerCase()} for this party, and was ${fit.was.word.toLowerCase()}.`}`;

/** What a model is asked: the scene, and which way each kind of foe goes, with no number. */
export const fitAsk = (page, words, fit) => ({
  system: 'You help a Dungeon Master fit a fight to the party. The app has worked out how many foes there are, and that is settled. '
    + 'Say in one or two short sentences, to the Dungeon Master, why there are more or fewer of them, out of what stands in the scene. '
    + 'Write no number at all, neither in digits nor in words. Say nothing about how hard the fight is, about hit points, Difficulty Classes or rules. Do not contradict the scene.',
  prompt: `THE SCENE: ${page.name || 'No name'}\n${words}\n\nTHE CHANGE\n${fit.foes.filter((f) => f.was !== f.now).map((f) => `${f.now > f.was ? 'More' : 'Fewer'} of these than before: ${f.name}`).join('\n')}`,
});

const NUMBER = /\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozens?|twenty|half|twice|double|pair|couple)\b/i;
/** Why such an answer cannot be used, or ''. */
export const fitWrong = (text) => (NUMBER.test(text) ? 'It said a number of its own, and the app has those, so it was thrown away.' : text.length > 600 ? 'It wrote more than a line or two, so it was thrown away.' : '');
